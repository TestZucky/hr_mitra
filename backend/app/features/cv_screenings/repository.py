"""Every query and write against `cv_screenings`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a list of applications cannot be made to report another HR's
decisions by passing the wrong ids.
"""

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlalchemy import CursorResult, Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import Scope
from app.features.cv_screenings.model import CvScreening, ScreeningDecision

# What `reason` says once the candidate it was written about has been
# forgotten. A sentence rather than an empty string: the column is not
# nullable, the HR still sees this row, and "" would read as a screening that
# explained nothing rather than one whose explanation was deliberately removed.
PURGED_REASON = "Removed: this candidate's data has passed its retention period."


async def newest_for(scope: Scope, application_ids: Sequence[UUID]) -> Sequence[CvScreening]:
    """The most recent screening of each of these applications, of the caller's.

    One row per application at most, and none for an application nothing has
    screened yet — which is every application until T17 registers the task that
    writes these.
    """
    return await scope.newest_per(
        CvScreening,
        CvScreening.application_id.in_(application_ids),
        group=CvScreening.application_id,
        newest=CvScreening.created_at,
    )


def last_decided(scope: Scope, decision: ScreeningDecision) -> Select[tuple[UUID]]:
    """The applications whose **latest** screening says this, as a subquery.

    For filtering a list of applications by what the engine decided (T20.1).
    The decision lives here rather than on `applications`, and the one that
    counts is the newest row — so a candidate re-screened after the
    requirements were corrected is filtered by the verdict that stands, not by
    one it used to have.

    **A subquery, never a query**: it is handed to the applications repository
    to nest inside a statement `Scope` has built, so the rows it returns can
    only ever narrow the caller's own.

    **Its owner filter is still load-bearing, not decoration.** `application_id`
    is a foreign key to `applications.id` and nothing stops a screening row
    from carrying one HR's id beside another's `hr_user_id` — the pair is only
    ever written consistently because `Scope` stamps it. Without the filter,
    one such row would decide what somebody else's list shows, since
    `DISTINCT ON` takes whichever is newest. There is a test that writes
    exactly that row. It is also what lets PostgreSQL start from the
    `hr_user_id` index rather than reading every screening in the table.

    `DISTINCT ON` rather than a correlated "no later row exists": it is the
    same shape `newest_per` uses and the same index (T10.2) answers it.
    """
    latest = (
        select(CvScreening.application_id, CvScreening.decision)
        .where(CvScreening.hr_user_id == scope.hr_user_id)
        .distinct(CvScreening.application_id)
        .order_by(CvScreening.application_id, CvScreening.created_at.desc())
        .subquery()
    )
    return select(latest.c.application_id).where(latest.c.decision == decision)


def last_scored(scope: Scope) -> Select[tuple[UUID, int]]:
    """Each application's latest screening and its match %, as a subquery —
    **leaving out a latest screening that is a REJECT**, and one with no %.

    What the strictness bar (T39.2, D17) is compared with. A REJECT is left out
    here rather than at the comparison because it is this module's rule: a
    rejection stands whatever its %, so no bar can be met by one. Same shape
    and owner filter as `last_decided`, for the same reasons.
    """
    latest = (
        select(CvScreening.application_id, CvScreening.decision, CvScreening.match_percent)
        .where(CvScreening.hr_user_id == scope.hr_user_id)
        .distinct(CvScreening.application_id)
        .order_by(CvScreening.application_id, CvScreening.created_at.desc())
        .subquery()
    )
    return select(latest.c.application_id, latest.c.match_percent).where(
        latest.c.decision != ScreeningDecision.REJECT, latest.c.match_percent.is_not(None)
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
    model_name: str | None = None,
    prompt_version: str | None = None,
) -> CvScreening:
    """One decision about one CV. **Never an update** — the table is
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
            model_name=model_name,
            prompt_version=prompt_version,
        )
    )


# Enough history for any application a person will look at. A screening is
# written by a task or a retry, so a row with more than this has been retried
# daily for a month — worth bounding, and worth noticing.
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

    **`matched_requirements` quotes the CV verbatim** — the prompt tells the
    model that evidence is "the words from the CV, copied exactly" — and
    `reason` is a paragraph written about the person. Both are the candidate's
    personal data living in a second table, and nulling the `applications` row
    does not touch either.

    `missing_requirements` and `uncertain_requirements` are left: they name
    requirements from the *job description*, and carry no evidence, so they say
    what the opening asked for rather than anything about who applied.

    The decision, the model and the prompt version stay, which is the same
    bargain the rest of retention makes — the HR keeps the record that a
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


async def standing_decision_counts(db: AsyncSession) -> list[tuple[str, int]]:
    """How many CVs stand at each decision — the **latest** screening of each,
    since an earlier one was superseded by the retry that followed it.

    **Deliberately not scoped**, for the owner dashboard (T41): a number per
    decision, and nothing that belongs to anybody. `DISTINCT ON` over the
    `(application_id, created_at)` index, as `Scope.newest_per` does.
    """
    standing = (
        select(CvScreening.decision)
        .distinct(CvScreening.application_id)
        .order_by(CvScreening.application_id, CvScreening.created_at.desc())
        .subquery()
    )
    rows = await db.execute(select(standing.c.decision, func.count()).group_by(standing.c.decision))
    return [(str(decision), int(count)) for decision, count in rows.all()]
