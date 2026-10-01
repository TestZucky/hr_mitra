"""Every query and write against `interviews`. The ORM does not leave this file.

Two kinds of access, kept apart by their signatures: **the HR's**, through a
`Scope` like every owned table, and **the candidate's**, by the hash of the
link's token, the link is their only credential, and it opens exactly one row.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import Scope
from app.features.interviews.model import (
    HeardState,
    Interview,
    InterviewResult,
    InterviewStatus,
)


async def insert(scope: Scope, interview: Interview) -> Interview:
    return await scope.insert(interview)


async def live_for(scope: Scope, application_id: UUID) -> Interview | None:
    """The one link of this candidate's that still works, if any."""
    return await scope.first(
        Interview,
        Interview.application_id == application_id,
        Interview.status == InterviewStatus.INVITED,
    )


async def live_among(
    scope: Scope, applications: Select[tuple[UUID]], now: datetime
) -> Sequence[Interview]:
    """The links still working for the applications the subquery names."""
    return await scope.all(
        Interview,
        Interview.application_id.in_(applications),
        Interview.status == InterviewStatus.INVITED,
        Interview.expires_at > now,
    )


async def latest_for(scope: Scope, application_id: UUID) -> Interview | None:
    """This candidate's newest interview, whatever became of it."""
    found = await scope.all(
        Interview,
        Interview.application_id == application_id,
        order_by=Interview.created_at.desc(),
        limit=1,
    )
    return found[0] if found else None


def unsure_undecided(scope: Scope) -> Select[tuple[UUID]]:
    """The applications with a call scored UNSURE and no link sent since, as a
    subquery: the ones only the HR can move on. **A subquery, never a query**,
    nested inside a statement `Scope` built, so it only narrows the caller's
    own rows."""
    live = select(Interview.application_id).where(
        Interview.hr_user_id == scope.hr_user_id, Interview.status == InterviewStatus.INVITED
    )
    return select(Interview.application_id).where(
        Interview.hr_user_id == scope.hr_user_id,
        Interview.status == InterviewStatus.COMPLETED,
        Interview.result == InterviewResult.UNSURE,
        Interview.application_id.not_in(live),
    )


def expired_unused(scope: Scope, now: datetime) -> Select[tuple[UUID]]:
    """The applications whose live link ran out before a completed call, as a
    subquery. Expired is INVITED past `expires_at`, never written."""
    return select(Interview.application_id).where(
        Interview.hr_user_id == scope.hr_user_id,
        Interview.status == InterviewStatus.INVITED,
        Interview.expires_at <= now,
    )


async def charged_among(scope: Scope, application_ids: Select[tuple[UUID]]) -> int:
    """How many of these applications' links hold or have spent an AI phone
    screen: every link but one that gave its screen back."""
    return await scope.count(
        Interview,
        Interview.application_id.in_(application_ids),
        Interview.allowance_released_at.is_(None),
    )


def invited(scope: Scope) -> Select[tuple[UUID]]:
    """The applications ever sent a link, as a subquery, whatever came of it."""
    return select(Interview.application_id).where(Interview.hr_user_id == scope.hr_user_id)


def attended(scope: Scope) -> Select[tuple[UUID]]:
    """The applications with a completed call, as a subquery."""
    return select(Interview.application_id).where(
        Interview.hr_user_id == scope.hr_user_id, Interview.status == InterviewStatus.COMPLETED
    )


def still_open(scope: Scope, now: datetime) -> Select[tuple[UUID]]:
    """The applications holding a link that has not run out yet, as a subquery."""
    return select(Interview.application_id).where(
        Interview.hr_user_id == scope.hr_user_id,
        Interview.status == InterviewStatus.INVITED,
        Interview.expires_at > now,
    )


def last_call_scored(scope: Scope, result: InterviewResult) -> Select[tuple[UUID]]:
    """The applications whose latest completed call was scored `result`, as a
    subquery. The latest because an UNSURE call can be followed by a resend
    and a second call, and that second one is where the candidate stands."""
    latest = (
        select(Interview.application_id, Interview.result)
        .where(
            Interview.hr_user_id == scope.hr_user_id,
            Interview.status == InterviewStatus.COMPLETED,
        )
        .distinct(Interview.application_id)
        .order_by(Interview.application_id, Interview.completed_at.desc())
        .subquery()
    )
    return select(latest.c.application_id).where(latest.c.result == result)


async def get(scope: Scope, interview_id: UUID, *, for_update: bool = False) -> Interview | None:
    return await scope.first(Interview, Interview.id == interview_id, for_update=for_update)


async def heard_not_sent(
    db: AsyncSession, waited: timedelta, gave_up: timedelta, limit: int
) -> list[tuple[UUID, UUID]]:
    """Calls the server heard whole whose link is still unused, their line
    closed between `gave_up` and `waited` ago, as `(id, owner)`.

    **Deliberately not scoped**, like `applications.repository.stranded`: the
    sweep that reads this is a fact about the pipeline, not an action on
    anybody's behalf. Most rows are calls the candidate left before the end,
    which the sweep passes over, so the window is what stops them being read
    every run for good. The age is the database's own clock.
    """
    rows = await db.execute(
        select(Interview.id, Interview.hr_user_id)
        .where(
            Interview.status == InterviewStatus.INVITED,
            Interview.heard_state == HeardState.HEARD,
            Interview.heard_until < func.now() - waited,
            Interview.heard_until >= func.now() - gave_up,
        )
        .order_by(Interview.heard_until)
        .limit(limit)
    )
    return [(interview_id, hr_user_id) for interview_id, hr_user_id in rows.all()]


async def expired_holding_a_screen(
    db: AsyncSession, now: datetime, limit: int
) -> Sequence[Interview]:
    """Links that ran out with no call ever started and still hold the AI
    phone screen they were paid with, locked, skipping any row another
    transaction holds.

    **Deliberately not scoped**: the sweep that reads this is a fact about
    the pipeline, not an action on anybody's behalf."""
    found = await db.scalars(
        select(Interview)
        .where(
            Interview.status == InterviewStatus.INVITED,
            Interview.expires_at <= now,
            Interview.started_at.is_(None),
            Interview.allowance_released_at.is_(None),
        )
        .order_by(Interview.expires_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    return found.all()


async def by_token_hash(
    db: AsyncSession, token_hash: str, *, for_update: bool = False
) -> Interview | None:
    """**Unscoped, on purpose**: the candidate has no account, and the token is
    what they hold instead. A hash of 32 random bytes is not something to guess,
    and the endpoints that call this are rate-limited per address."""
    statement = select(Interview).where(Interview.token_hash == token_hash)
    if for_update:
        statement = statement.with_for_update()
    found = await db.scalars(statement)
    return found.first()


async def of_applications(db: AsyncSession, application_ids: Sequence[UUID]) -> Sequence[Interview]:
    """Every interview of these applications, for erasure and the retention
    purge, which are done across what they select and belong to nobody."""
    if not application_ids:
        return []
    found = await db.scalars(select(Interview).where(Interview.application_id.in_(application_ids)))
    return found.all()
