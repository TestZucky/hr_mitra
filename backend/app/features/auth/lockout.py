"""Locking one account after repeated wrong passwords.

The per-address limit in `rate_limit.py` does not cover this: an attacker with
a list of addresses spends one guess per address and never trips it, while one
account is guessed at from everywhere. This counts against the **account**.

The counter lives in Redis, because a count of recent mistakes is not a record.
The lock itself is a column, because a lock that a restart forgets is not a
lock — that is the split `docs/database-schema.md` calls for.
"""

import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.audit_logs import service as audit_logs
from app.features.hr_users import service as hr_users

logger = logging.getLogger(__name__)

# Fewer than the per-address allowance: this is one account being guessed at,
# which is a narrower and more deliberate thing than ten wrong passwords from
# an office.
MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)

# How long the account is unusable once locked. Long enough to make guessing
# pointless, short enough that a real HR who has mistyped five times is not
# filing a support request.
LOCKED_FOR = timedelta(minutes=15)

# What this event is called in `audit_logs`. Never reword one in use: the trail
# is read by matching on it.
LOCKED_OUT = "auth.locked_out"


def _key(hr_user_id: UUID) -> str:
    return f"login:failures:account:{hr_user_id}"


def is_locked(locked_until: datetime | None) -> bool:
    return locked_until is not None and locked_until > datetime.now(UTC)


async def record_failure(
    client: Redis,
    session_factory: async_sessionmaker[AsyncSession],
    hr_user_id: UUID,
    locked_until: datetime | None,
    ip: str,
) -> None:
    """Count one wrong password against the account, and lock it at the limit.

    **Does nothing while the account is already locked.** Otherwise an attacker
    who kept guessing would keep pushing the lock out, and a fifteen-minute
    inconvenience would become a way to keep a real HR out of their account
    indefinitely — the denial of service that account lockout is famous for.
    """
    if is_locked(locked_until):
        return

    try:
        async with client.pipeline(transaction=True) as pipe:
            pipe.incr(_key(hr_user_id))
            pipe.expire(_key(hr_user_id), WINDOW, nx=True)
            failures, _ = await pipe.execute()
    except RedisError:
        # Same as the per-address counter: the caller is already being told
        # their password was wrong, and this must not turn that into an error.
        logger.warning("failure not counted", extra={"event": "auth.lockout_unavailable"})
        return

    if int(failures) >= MAX_FAILURES:
        await _lock(session_factory, hr_user_id, ip)


async def clear(client: Redis, hr_user_id: UUID) -> None:
    """Forget the failures after a sign-in that worked.

    Otherwise mistyping four times over a fortnight and getting it right in
    between would still end in a locked account.
    """
    try:
        await client.delete(_key(hr_user_id))
    except RedisError:
        logger.warning("failures not cleared", extra={"event": "auth.lockout_unavailable"})


async def _lock(
    session_factory: async_sessionmaker[AsyncSession], hr_user_id: UUID, ip: str
) -> None:
    """Write the lock in a session of its own, and commit it.

    The request this happens in is about to raise — the password was wrong —
    and the request's own session will be rolled back. A lock recorded there
    would be rolled back with it, which is to say never recorded at all.
    """
    until = datetime.now(UTC) + LOCKED_FOR
    async with session_factory() as db:
        await hr_users.lock(db, hr_user_id, until)
        await db.commit()

    await audit_logs.record_regardless(
        session_factory, action=LOCKED_OUT, hr_user_id=hr_user_id, ip_address=ip
    )
    logger.warning("account locked", extra={"event": LOCKED_OUT, "hrUserId": str(hr_user_id)})
