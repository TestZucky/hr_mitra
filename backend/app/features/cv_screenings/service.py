"""The rules about screening decisions, with no idea that HTTP exists.

The one the table's shape forces on every reader: **the latest screening
wins.** Rows are append-only, so a re-run leaves the previous decision in
place, and code that forgets this shows the HR an answer that was superseded.
It is written once, here, rather than in each of T14.2, T19 and T20 — which is
also what stops `applications` from querying this table itself.

And the other direction: **a screening is recorded, never edited.** The write
below is the one seam for it, so `applications` does not reach into this
feature's rows and T17.3 has somewhere to put a real decision rather than
inventing a second path to the same table.
"""

import logging
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Select

from app.core.llm import LlmClient
from app.core.ownership import Scope
from app.features.cv_screenings import matching, policy, repository, rules
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.cv_screenings.rules import Verdict

logger = logging.getLogger(__name__)

# What this event is called in the log. Never reword one in use.
SCREENING_RECORDED = "screening.recorded"


def decided(scope: Scope, decision: ScreeningDecision) -> Select[tuple[UUID]]:
    """Which applications the engine last decided this about (T20.1).

    A subquery for `applications` to filter its own list with, rather than a
    list of ids read out and passed back in: the ids are only ever wanted
    *inside* another query, and reading a few thousand of them into Python to
    put them straight back into an `IN` is a page whose cost grows with how
    much an HR has uploaded.

    The rule it carries is this module's: **the latest screening wins**, so a
    candidate re-screened after the requirements were corrected is filtered by
    the verdict that stands rather than one it used to have.
    """
    return repository.last_decided(scope, decision)


def scored(scope: Scope) -> Select[tuple[UUID, int]]:
    """Each application's standing match % — the latest screening's, and never
    a REJECT's (D17) — for the strictness bar to be compared with (T39.2)."""
    return repository.last_scored(scope)


def screened(scope: Scope) -> Select[tuple[UUID]]:
    """Which applications have been screened at all — what "pending" is the
    absence of."""
    return repository.ever_screened(scope)


async def latest_screenings_of(
    scope: Scope, application_ids: Sequence[UUID]
) -> dict[UUID, CvScreening]:
    """The screening that stands for each of these applications — its decision,
    and since T39.1 its match %, which is why the row and not only the decision.

    An application that has not been screened is **absent from the result**
    rather than mapped to a value meaning "none": a caller that has to invent
    that value is a caller that can get it wrong, and "not screened yet" is
    already what a missing key says.

    An empty list of ids answers `{}` without a query — a page of no
    applications is a real page, and asking the database `IN ()` to find that
    out is a round trip for an answer already in hand.
    """
    if not application_ids:
        return {}

    newest = await repository.newest_for(scope, application_ids)
    return {screening.application_id: screening for screening in newest}


def fit(requirements: list[dict[str, Any]], parsed_data: dict[str, Any] | None) -> int:
    """How well a CV fits an opening, as a number to compare openings by (T35.1).

    Each requirement the rules find `MET` scores 2 if it is required and 1 if
    it is preferred; nothing else scores. **Rules only, no model**: this is
    asked once per opening for every CV uploaded without one, and the one
    screening that follows is where the model is paid for. The rules are
    strict — a near miss is `UNKNOWN`, not `MET` — so a score is evidence the
    CV actually says these things, and 0 means it says none of them.

    Never a decision. A high score picks which opening to screen against; the
    screening is what decides.
    """
    return sum(
        2 if checked.requirement.get("necessity") == "REQUIRED" else 1
        for checked in rules.check_all(requirements, parsed_data)
        if checked.verdict is Verdict.MET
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
    model_name: str | None = None,
    prompt_version: str | None = None,
) -> CvScreening:
    """Write down what was decided about one CV.

    The three lists and the provenance default to nothing, because there is a
    real caller with none of them: a CV nobody could read (T15.2) is a REVIEW
    with a reason and no requirements examined and no model consulted. Making
    it pass three empty lists to say so would be ceremony.

    **`model_name` and `prompt_version` are null when no model ran** — the
    rules settled everything, or nothing could be read. Naming a model there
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


async def decide_about(
    llm: LlmClient,
    *,
    requirements: list[dict[str, Any]],
    parsed_data: dict[str, Any] | None,
    cv_text: str,
) -> tuple[policy.Decision, str | None, str | None]:
    """The three layers, and nothing written down.

    Rules first (T17.1), the model only for what they could not settle (T17.2),
    then the policy that turns both into PASS, REJECT or REVIEW (T17.3).
    Answers the decision and the model and prompt that contributed to it.

    **Separate from writing it so that T18 can measure the engine rather than a
    copy of it.** An evaluation runner that reassembled these three calls itself
    would drift from the product the first time the order changed, and would
    report a score for something nobody ships.

    The model name and prompt version are `None` when no model ran — the
    ordinary case for an opening whose requirements the rules settled outright.
    """
    checked = rules.check_all(requirements, parsed_data)
    unresolved = [item.requirement for item in checked if item.verdict == Verdict.UNKNOWN]
    resolved, model_name, prompt_version = await matching.resolve(
        llm, requirements=unresolved, cv_text=cv_text
    )
    decided = policy.decide(policy.combine(checked, resolved), parsed_data)
    return decided, model_name, prompt_version


async def screen(
    scope: Scope,
    llm: LlmClient,
    *,
    application_id: UUID,
    requirements: list[dict[str, Any]],
    parsed_data: dict[str, Any] | None,
    cv_text: str,
) -> CvScreening:
    """Decide one CV against one opening, and write the decision down.

    **The only way in for the product**: `applications` asks this and gets a
    row back, and cannot reach past any of the three layers. The deciding
    itself is `decide_about` above, which T18 runs without writing anything.
    """
    decided, model_name, prompt_version = await decide_about(
        llm, requirements=requirements, parsed_data=parsed_data, cv_text=cv_text
    )
    return await record(
        scope,
        application_id=application_id,
        decision=decided.decision,
        reason=decided.reason,
        matched=[item.stored() for item in decided.matched],
        missing=[item.stored() for item in decided.missing],
        uncertain=[item.stored() for item in decided.uncertain],
        match_percent=decided.match_percent,
        model_name=model_name,
        prompt_version=prompt_version,
    )


async def history_of(scope: Scope, application_id: UUID) -> Sequence[CvScreening]:
    """Every screening of one application, newest first — the latest is [0].

    The same rule `latest_screenings_of` applies, in the shape one application's page
    needs (T19.1). **The history is the point**, not a byproduct: a retry
    leaves the old decision in place (T17.4), and "the model used to say REJECT
    and now says REVIEW" is only visible if somebody kept both.
    """
    return await repository.all_for(scope, application_id)
