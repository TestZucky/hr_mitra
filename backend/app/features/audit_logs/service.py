"""Recording what happened.

Which transaction a row belongs in depends on what it records:

- **What succeeded** goes in the caller's own transaction, so the row and the
  thing it describes stand or fall together. A row saying an account was
  created, for an account that was not, is worse than no row — and a row
  referring to one that has not been committed yet cannot even be written, as
  its foreign key has nothing to point at.
- **What was refused** goes in a transaction of its own, because the request
  recording it is about to be rolled back, and a row written there would go
  with it — leaving no trace of exactly the event most worth having one.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.audit_logs import repository
from app.features.audit_logs.model import AuditLog


async def record(
    db: AsyncSession,
    *,
    action: str,
    hr_user_id: UUID | None,
    ip_address: str | None,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
) -> None:
    """Write one event as part of the caller's transaction. For what succeeded."""
    await repository.insert(
        db,
        action=action,
        hr_user_id=hr_user_id,
        ip_address=ip_address,
        entity_type=entity_type,
        entity_id=entity_id,
    )


async def record_regardless(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    action: str,
    hr_user_id: UUID | None,
    ip_address: str | None,
) -> None:
    """Write one event in a transaction of its own. For what was refused.

    `hr_user_id` is `None` when there is no known actor — a sign-in attempt for
    an address that belongs to nobody. What was typed is deliberately **not**
    recorded: an unknown address is personal data belonging to whoever owns it,
    and this table is built to outlive account deletion (T30). The cost is real
    and accepted — a failure against an address with no account says only that
    it happened, and from where.

    Errors are not swallowed. A trail that quietly drops entries is worse than
    one that fails loudly, and a database that cannot take this row could not
    have served the request that caused it either.
    """
    async with session_factory() as db:
        await repository.insert(db, action=action, hr_user_id=hr_user_id, ip_address=ip_address)
        await db.commit()


class Category(StrEnum):
    """The feature an action belongs to, which is how a person reads this.

    Actions are named `feature.what_happened`, so the category is the prefix.
    It is an enum rather than free text because it is an alternative to
    scanning twenty exact action names — a filter offering those is a filter
    nobody uses, and this is the grouping somebody actually thinks in:
    "anything about my account", "anything about this opening", "anything about
    candidates".
    """

    AUTH = "auth"
    JOB = "job"
    APPLICATION = "application"
    # Only an owner's trail has these: every read of `/admin` (D19).
    ADMIN = "admin"


@dataclass(frozen=True, slots=True)
class Trail:
    """One page of somebody's own history, and how to ask for the next."""

    entries: list[AuditLog]
    # Null on the last page, which is all a client needs in order to stop.
    next_cursor: int | None


async def trail_for(
    db: AsyncSession,
    hr_user_id: UUID,
    *,
    action: str | None = None,
    category: Category | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    after: int | None = None,
    limit: int,
) -> Trail:
    """This HR's own entries, newest first (T20a.2).

    Under D10 the trail is not an oversight tool for an administrator — there
    are none — it is **the HR's own record**, and the question it answers is
    "did I do that, or did somebody with my password?".

    Asks for one row more than the page holds. That row is never returned; it
    is only how "is there more?" is answered without counting a table that every
    request appends to.
    """
    found = await repository.page_for(
        db,
        hr_user_id,
        action=action,
        category=category.value if category else None,
        since=since,
        until=until,
        after=after,
        limit=limit + 1,
    )
    page = found[:limit]
    return Trail(entries=page, next_cursor=page[-1].id if len(found) > limit else None)


async def last_active(db: AsyncSession, hr_user_ids: Collection[UUID]) -> dict[UUID, datetime]:
    """When each of these HRs last did anything recorded — signing in, uploading,
    deciding. The trail is the one place every such act lands, which is why it,
    and not the sessions table, answers "last active" (T41). Absent for an HR
    who has done nothing recorded."""
    return await repository.latest_per_hr(db, hr_user_ids)
