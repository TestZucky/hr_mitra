"""Every query and write against `interviews`. The ORM does not leave this file.

Two kinds of access, kept apart by their signatures: **the HR's**, through a
`Scope` like every owned table, and **the candidate's**, by the hash of the
link's token, the link is their only credential, and it opens exactly one row.
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import Scope
from app.features.interviews.model import Interview, InterviewStatus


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
