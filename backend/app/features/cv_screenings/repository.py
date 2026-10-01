"""Every query and write against `cv_screenings`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a list of applications cannot be made to report another HR's
decisions by passing the wrong ids.
"""

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlalchemy import CursorResult, Select, and_, case, func, literal, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.ownership import Scope
from app.core.scoring import MUST_HAVE_GATE, REVIEW_BAND
from app.features.cv_screenings.model import CvScreening, ScreeningDecision

# What `reason` says once the candidate it was written about has been
# forgotten. A sentence rather than an empty string: the column is not
# nullable, the HR still sees this row, and "" would read as a screening that
# explained nothing rather than one whose explanation was deliberately removed.
PURGED_REASON = "Removed: this candidate's data has passed its retention period."


async def newest_for(scope: Scope, application_ids: Sequence[UUID]) -> Sequence[CvScreening]:
    """The most recent screening of each of these applications, of the caller's.

    One row per application at most, and none for an application nothing has
    screened yet, which is every application until T17 registers the task that
    writes these.
    """
    return await scope.newest_per(
        CvScreening,
        CvScreening.application_id.in_(application_ids),
        group=CvScreening.application_id,
        newest=CvScreening.created_at,
    )


def _latest(scope: Scope | None) -> Any:
    """Each application's latest screening, its decision and its %, as a
    subquery. `scope` None is every HR's, for the owner's counts.

    **The owner filter is load-bearing, not decoration.** `application_id` is
    a foreign key to `applications.id` and nothing stops a screening row from
    carrying one HR's id beside another's `hr_user_id`, the pair is only ever
    written consistently because `Scope` stamps it. Without the filter, one
    such row would decide what somebody else's list shows, since `DISTINCT ON`
    takes whichever is newest; there is a test that writes exactly that row.
    It is also what lets PostgreSQL start from the `hr_user_id` index.
    """
    latest = select(
        CvScreening.application_id,
        CvScreening.decision,
        CvScreening.match_percent,
        CvScreening.must_have_percent,
    )
    if scope is not None:
        latest = latest.where(CvScreening.hr_user_id == scope.hr_user_id)
    return (
        latest.distinct(CvScreening.application_id)
        .order_by(CvScreening.application_id, CvScreening.created_at.desc())
        .subquery()
    )


def _standing(latest: Any, bar: Any) -> ColumnElement[str]:
    """`policy.against_bar`, in SQL, the same rule, for the lists that filter
    and count by it. A test runs both over every case and compares them."""
    decision, percent = latest.c.decision, latest.c.match_percent
    must = latest.c.must_have_percent
    return case(
        (decision == ScreeningDecision.REJECT, literal(ScreeningDecision.REJECT.value)),
        (or_(percent.is_(None), bar.is_(None)), decision),
        (
            and_(percent >= bar, or_(must.is_(None), must >= MUST_HAVE_GATE)),
            literal(ScreeningDecision.PASS.value),
        ),
        (percent >= bar, literal(ScreeningDecision.REVIEW.value)),
        (percent >= bar - REVIEW_BAND, literal(ScreeningDecision.REVIEW.value)),
        else_=literal(ScreeningDecision.REJECT.value),
    )


def standing_as(
    scope: Scope, bars: Select[tuple[UUID, int]], decision: ScreeningDecision
) -> Select[tuple[UUID]]:
    """The applications whose latest screening **stands** at this decision
    against their opening's bar (D23), as a subquery.

    `bars` is each application's bar, from `applications`; one with no row
    there is in no opening, and its screening's own decision stands. **A
    subquery, never a query**: it is nested inside a statement `Scope` has
    built, so it can only ever narrow the caller's own rows.
    """
    latest = _latest(scope)
    bar = bars.subquery()
    return (
        select(latest.c.application_id)
        .outerjoin(bar, bar.c.id == latest.c.application_id)
        .where(_standing(latest, bar.c.min_match_percent) == decision)
    )


def ever_screened(scope: Scope) -> Select[tuple[UUID]]:
    """The applications that have any screening at all, as a subquery.

    What "pending" is the absence of: a CV nothing has decided about yet, which
    is one waiting for the worker, one being read, and one that could not be
    read. The list groups them because the question the filter answers is "what
    do I still have no answer for", and the rows say which is which (T14.4).
    """
    return select(CvScreening.application_id).where(CvScreening.hr_user_id == scope.hr_user_id)


async def insert(
    scope: Scope,
    *,
    application_id: UUID,
    decision: ScreeningDecision,
    reason: str,
    matched_requirements: list[dict[str, Any]] | None = None,
    missing_requirements: list[dict[str, Any]] | None = None,
    uncertain_requirements: list[dict[str, Any]] | None = None,
    match_percent: int | None = None,
    score_breakdown: dict[str, Any] | None = None,
    must_have_percent: int | None = None,
    model_name: str | None = None,
    prompt_version: str | None = None,
) -> CvScreening:
    """One decision about one CV. **Never an update**, the table is
    append-only, and a re-run leaves the previous row where it is.

    The three lists default to empty rather than null, so "nothing was missing"
    and "nobody looked" are not the same value to read back. `model_name` and
    `prompt_version` stay null when no model was called: the rules in code
    settled it (T17.1), or nothing could be read at all (T15.2), and naming a
    model there would claim something that never ran.
    """
    return await scope.insert(
        CvScreening(
            application_id=application_id,
            decision=decision,
            reason=reason,
            matched_requirements=matched_requirements or [],
            missing_requirements=missing_requirements or [],
            uncertain_requirements=uncertain_requirements or [],
            match_percent=match_percent,
            score_breakdown=score_breakdown,
            must_have_percent=must_have_percent,
            model_name=model_name,
            prompt_version=prompt_version,
        )
    )


# Enough history for any application a person will look at. A screening is
# written by a task or a retry, so a row with more than this has been retried
# daily for a month, worth bounding, and worth noticing.
MAX_HISTORY = 30


async def all_for(scope: Scope, application_id: UUID) -> Sequence[CvScreening]:
    """Every screening of one application, newest first.

    Ordered on `created_at` rather than `id`: a uuid7 sorts by the millisecond
    it was made and two in one millisecond sort at random, and `created_at` is
    the column the index is built on (T10.2).
    """
    return await scope.all(
        CvScreening,
        CvScreening.application_id == application_id,
        order_by=CvScreening.created_at.desc(),
        limit=MAX_HISTORY,
    )


async def forget_candidate_in(db: AsyncSession, application_ids: Sequence[UUID]) -> int:
    """Strip the candidate out of these applications' screenings (T30.1).

    **`matched_requirements` quotes the CV verbatim**, the prompt tells the
    model that evidence is "the words from the CV, copied exactly", and
    `reason` is a paragraph written about the person. Both are the candidate's
    personal data living in a second table, and nulling the `applications` row
    does not touch either.

    `missing_requirements` and `uncertain_requirements` are left: they name
    requirements from the *job description*, and carry no evidence, so they say
    what the opening asked for rather than anything about who applied.

    The decision, the model and the prompt version stay, which is the same
    bargain the rest of retention makes, the HR keeps the record that a
    screening happened and what it concluded.

    Not scoped, like the rest of the purge: retention is a fact about the
    system and is reachable from no request.
    """
    if not application_ids:
        return 0

    scrubbed: CursorResult[Any] = cast(
        "CursorResult[Any]",
        await db.execute(
            update(CvScreening)
            .where(CvScreening.application_id.in_(application_ids))
            .values(matched_requirements=[], reason=PURGED_REASON)
        ),
    )
    return scrubbed.rowcount


async def standing_decision_counts(
    db: AsyncSession, bars: Select[tuple[UUID, int]]
) -> list[tuple[str, int]]:
    """How many CVs stand at each decision against their bar (D23), the
    **latest** screening of each, since an earlier one was superseded by the
    retry that followed it.

    **Deliberately not scoped**, for the owner dashboard (T41): a number per
    decision, and nothing that belongs to anybody. `bars` is every
    application's bar, unscoped likewise.
    """
    latest = _latest(None)
    bar = bars.subquery()
    standing = (
        select(_standing(latest, bar.c.min_match_percent).label("decision"))
        .outerjoin(bar, bar.c.id == latest.c.application_id)
        .subquery()
    )
    rows = await db.execute(select(standing.c.decision, func.count()).group_by(standing.c.decision))
    return [(str(decision), int(count)) for decision, count in rows.all()]
