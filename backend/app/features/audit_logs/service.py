"""Recording what happened, in a way the thing that happened cannot undo.

Every write here opens **its own session and commits it**. An audit trail is a
record of what was attempted, so it must not be contingent on the attempt
succeeding: a failed sign-in rolls its request back, and a row written in that
request's session would roll back with it — leaving no trace of exactly the
event most worth having one.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.audit_logs import repository


async def record(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    action: str,
    hr_user_id: UUID | None,
    ip_address: str | None,
) -> None:
    """Write one event.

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
