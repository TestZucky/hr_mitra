"""Every query and write against `interviews`. The ORM does not leave this file.

Two kinds of access, kept apart by their signatures: **the HR's**, through a
`Scope` like every owned table, and **the candidate's**, by the hash of the
link's token, the link is their only credential, and it opens exactly one row.
"""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import Scope
from app.features.interviews.model import Interview, InterviewResult, InterviewStatus


async def insert(scope: Scope, interview: Interview) -> Interview:
    return await scope.insert(interview)


async def live_for(scope: Scope, application_id: UUID) -> Interview | None:
    """The one link of this candidate's that still works, if any."""
    return await scope.first(
        Interview,
        Interview.application_id == application_id,
        Interview.status == InterviewStatus.INVITED,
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


async def calls_sent(scope: Scope) -> int:
    """How many AI phone screens the caller has sent, for the free plan's
    limit. A link replaced by a resend is not counted: the new one is."""
    return await scope.count(Interview, Interview.status != InterviewStatus.CANCELLED)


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


async def get(scope: Scope, interview_id: UUID) -> Interview | None:
    return await scope.first(Interview, Interview.id == interview_id)


async def by_token_hash(db: AsyncSession, token_hash: str) -> Interview | None:
    """**Unscoped, on purpose**: the candidate has no account, and the token is
    what they hold instead. A hash of 32 random bytes is not something to guess,
    and the endpoints that call this are rate-limited per address."""
    found = await db.scalars(select(Interview).where(Interview.token_hash == token_hash))
    return found.first()


async def of_applications(db: AsyncSession, application_ids: Sequence[UUID]) -> Sequence[Interview]:
    """Every interview of these applications, for erasure and the retention
    purge, which are done across what they select and belong to nobody."""
    if not application_ids:
        return []
    found = await db.scalars(select(Interview).where(Interview.application_id.in_(application_ids)))
    return found.all()
