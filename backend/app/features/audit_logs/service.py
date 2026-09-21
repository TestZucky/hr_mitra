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

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.audit_logs import repository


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
