"""The rules about screening decisions, with no idea that HTTP exists.

The one the table's shape forces on every reader: **the latest screening
wins.** Rows are append-only, so a re-run leaves the previous decision in
place, and code that forgets this shows the HR an answer that was superseded.
It is written once, here, rather than in each of T14.2, T19 and T20, which is
also what stops `applications` from querying this table itself.

And the other direction: **a screening is recorded, never edited.** The write
below is the one seam for it, so `applications` does not reach into this
feature's rows and T17.3 has somewhere to put a real decision rather than
inventing a second path to the same table.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

from sqlalchemy import Select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scoring
from app.core.ownership import Scope
from app.features.cv_screenings import matching, policy, repository, rubric, rules
from app.features.cv_screenings.matching import MatchVerdict
from app.features.cv_screenings.model import CvScreening, ScreeningDecision

logger = logging.getLogger(__name__)

# What this event is called in the log. Never reword one in use.
SCREENING_RECORDED = "screening.recorded"


@dataclass(frozen=True, slots=True)
class Standing:
    """A screening as it stands against its opening's bar (D23): the row as
    the engine wrote it, and the verdict and sentence a person is shown. The
    row is never changed, the bar moves, so this is worked out each time."""

    screening: CvScreening
    decision: ScreeningDecision
    reason: str


def stand(screening: CvScreening, bar: int | None) -> Standing:
    """This screening against this bar, or against none for a CV in no opening."""
    return Standing(
        screening=screening,
        decision=policy.against_bar(
            screening.decision, screening.match_percent, bar, screening.must_have_percent
        ),
        reason=policy.reason_against_bar(
            decision=screening.decision,
            reason=screening.reason,
            match_percent=screening.match_percent,
            bar=bar,
            missing=screening.missing_requirements,
            uncertain=screening.uncertain_requirements,
            must_have_percent=screening.must_have_percent,
        ),
    )


def standing_as(
    scope: Scope, bars: Select[tuple[UUID, int]], decision: ScreeningDecision
) -> Select[tuple[UUID]]:
    """Which applications **stand** at this decision against their bar (D23),
    as a subquery for `applications` to filter and count its own list with.

    `bars` is each application's bar, which `applications` knows and this
    module does not. The rules it carries are this module's: **the latest
    screening wins**, and the bar decides except where a hard rule failed.
    """
    return repository.standing_as(scope, bars, decision)


def screened(scope: Scope) -> Select[tuple[UUID]]:
    """Which applications have been screened at all, what "pending" is the
    absence of."""
    return repository.ever_screened(scope)


async def latest_screenings_of(
    scope: Scope, application_ids: Sequence[UUID]
) -> dict[UUID, CvScreening]:
    """The screening that stands for each of these applications, its decision,
    and since T39.1 its match %, which is why the row and not only the decision.

    An application that has not been screened is **absent from the result**
    rather than mapped to a value meaning "none": a caller that has to invent
    that value is a caller that can get it wrong, and "not screened yet" is
    already what a missing key says.

    An empty list of ids answers `{}` without a query, a page of no
    applications is a real page, and asking the database `IN ()` to find that
    out is a round trip for an answer already in hand.
    """
    if not application_ids:
        return {}

    newest = await repository.newest_for(scope, application_ids)
    return {screening.application_id: screening for screening in newest}


def scoring_items(profile: dict[str, Any] | None) -> list[dict[str, Any]]:
    """What a role profile adds to an opening's numbered items for the read
    of a CV: scored, never deciding (`rubric.scoring_items`)."""
    return rubric.scoring_items(profile)


def fit(
    requirements: list[dict[str, Any]],
    parsed_data: dict[str, Any] | None,
    answered: list[matching.Resolved],
) -> int:
    """How well a CV fits an opening, as a number to compare openings by (T35.1).

    Each requirement the CV is shown to meet scores 2 if it is required and 1
    if it is preferred; nothing else scores. "Shown to meet" is what the
    screening itself would count as matched, the rules' `MET`, or the model's
    `MATCHED` with a quote where the rules could not tell, so the opening a CV
    is placed in is the one its screening will find the most in. **No call of
    its own**: the answers come from the one read of the CV that asked about
    every recruiting opening at once. 0 means the CV shows none of it.

    Never a decision. A high score picks which opening to screen against; the
    screening is what decides.
    """
    return sum(
        scoring.REQUIRED_WEIGHT if outcome.required else scoring.PREFERRED_WEIGHT
        for outcome in policy.combine(rules.check_all(requirements, parsed_data), answered)
        if outcome.verdict is MatchVerdict.MATCHED
    )


async def record(
    scope: Scope,
    *,
    application_id: UUID,
    decision: ScreeningDecision,
    reason: str,
    matched: list[dict[str, Any]] | None = None,
    missing: list[dict[str, Any]] | None = None,
    uncertain: list[dict[str, Any]] | None = None,
    match_percent: int | None = None,
    score_breakdown: dict[str, Any] | None = None,
    must_have_percent: int | None = None,
    model_name: str | None = None,
    prompt_version: str | None = None,
) -> CvScreening:
    """Write down what was decided about one CV.

    The three lists and the provenance default to nothing, because there is a
    real caller with none of them: a CV nobody could read (T15.2) is a REVIEW
    with a reason and no requirements examined and no model consulted. Making
    it pass three empty lists to say so would be ceremony.

    **`model_name` and `prompt_version` are null when no model answered**,
    the CV had no text, or the model could not read it. Naming a model there
    would claim something that never happened, and T18 reads these rows.

    The decision is logged; **the reason is not**, beyond the fact of it. It is
    written about a named candidate from the text of their CV, and logs are not
    somewhere a candidate's file should end up.
    """
    screening = await repository.insert(
        scope,
        application_id=application_id,
        decision=decision,
        reason=reason,
        matched_requirements=matched,
        missing_requirements=missing,
        uncertain_requirements=uncertain,
        match_percent=match_percent,
        score_breakdown=score_breakdown,
        must_have_percent=must_have_percent,
        model_name=model_name,
        prompt_version=prompt_version,
    )
    logger.info(
        "a CV was screened",
        extra={
            "event": SCREENING_RECORDED,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application_id),
            "decision": decision,
            "matched": len(matched or []),
            "missing": len(missing or []),
            "uncertain": len(uncertain or []),
            "matchPercent": match_percent,
            "model": model_name,
            "promptVersion": prompt_version,
        },
    )
    return screening


def decide_about(
    *,
    requirements: list[dict[str, Any]],
    parsed_data: dict[str, Any] | None,
    answered: list[matching.Resolved],
    profile: dict[str, Any] | None = None,
    place: rubric.Place | None = None,
) -> policy.Decision:
    """The three layers, and nothing written down.

    Rules first (T17.1), the model's answers only for what they could not
    settle (T17.2), then the policy that turns both into PASS, REJECT or REVIEW
    (T17.3). **No model call here**: the answers came with the one read of the
    CV (`applications.candidates.read`), so this is arithmetic over data and
    the same inputs always decide the same way.

    **Separate from writing it so that T18 can measure the engine rather than a
    copy of it.** An evaluation runner that reassembled these three calls itself
    would drift from the product the first time the order changed, and would
    report a score for something nobody ships.
    """
    # The requirements, then the role profile's scoring items, in the order
    # the read asked about them (`applications._read`).
    items = [*requirements, *rubric.scoring_items(profile)]
    outcomes = policy.combine(rules.check_all(items, parsed_data), answered)
    # **Only the requirements decide** PASS, REVIEW or REJECT; the scoring
    # items add to the score alone (2026-10-02).
    decided = policy.decide(
        [item for item in outcomes if item.requirement.get("kind") not in rubric.SCORED_ONLY],
        parsed_data,
    )
    scored = rubric.breakdown(
        [rubric.Judged(item.requirement, item.verdict, item.evidence) for item in outcomes],
        parsed_data,
        profile,
        place,
    )
    return replace(decided, match_percent=scored["total"] if scored else None, breakdown=scored)


async def screen(
    scope: Scope,
    *,
    application_id: UUID,
    requirements: list[dict[str, Any]],
    parsed_data: dict[str, Any] | None,
    answered: list[matching.Resolved],
    model_name: str | None,
    prompt_version: str | None,
    profile: dict[str, Any] | None = None,
    place: rubric.Place | None = None,
) -> CvScreening:
    """Decide one CV against one opening, and write the decision down.

    **The only way in for the product**: `applications` asks this and gets a
    row back, and cannot reach past any of the three layers. The deciding
    itself is `decide_about` above, which T18 runs without writing anything.

    `model_name` and `prompt_version` are the read's, and null when the model
    could not read the CV, nothing it said went into this decision then.

    **A CV the model could not read has no match %.** Every requirement the
    rules could not settle is then uncertain, and half credit for each is 50%,
    a number about nothing: under a bar of 60 it rejected the candidate, and
    under a bar of 50 it passed them to a phone screen, when all that happened
    was a model that answered out of shape. Without a % the decision stands as
    REVIEW for a person (`policy.against_bar`); a failed rule still rejects.
    """
    decided = decide_about(
        requirements=requirements,
        parsed_data=parsed_data,
        answered=answered,
        profile=profile,
        place=place,
    )
    read_by_model = model_name is not None
    return await record(
        scope,
        application_id=application_id,
        decision=decided.decision,
        reason=decided.reason,
        matched=[item.stored() for item in decided.matched],
        missing=[item.stored() for item in decided.missing],
        uncertain=[item.stored() for item in decided.uncertain],
        match_percent=decided.match_percent if read_by_model else None,
        score_breakdown=decided.breakdown if read_by_model else None,
        must_have_percent=(
            decided.breakdown.get("must_have_percent")
            if read_by_model and decided.breakdown
            else None
        ),
        model_name=model_name,
        prompt_version=prompt_version,
    )


async def history_of(scope: Scope, application_id: UUID) -> Sequence[CvScreening]:
    """Every screening of one application, newest first, the latest is [0].

    The same rule `latest_screenings_of` applies, in the shape one application's page
    needs (T19.1). **The history is the point**, not a byproduct: a retry
    leaves the old decision in place (T17.4), and "the model used to say REJECT
    and now says REVIEW" is only visible if somebody kept both.
    """
    return await repository.all_for(scope, application_id)


async def standing_decisions(
    db: AsyncSession, bars: Select[tuple[UUID, int]]
) -> dict[ScreeningDecision, int]:
    """Every decision, with the number of CVs standing at it across every HR,
    zero included. For the owner (T41), never an HR. `bars` is every
    application's bar, from `applications`."""
    found = dict(await repository.standing_decision_counts(db, bars))
    return {decision: found.get(decision, 0) for decision in ScreeningDecision}
