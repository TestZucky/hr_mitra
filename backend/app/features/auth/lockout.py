"""Locking one account against one address after repeated wrong passwords.

The per-address limit in `rate_limit.py` is looser than this, ten guesses at
any accounts at all; this is five at **one account**, which is a narrower and
more deliberate thing to be doing.

**Per account and address, never per account alone.** A lock on the whole
account let anybody who knew an address keep its HR out: five wrong passwords
from anywhere, every fifteen minutes, forever. Counted per pair, a stranger's
guesses lock only the stranger's address out of that account, and the HR signs
in from their own as usual. What bounds an attacker working from many
addresses is each address's own allowance, here and in `rate_limit.py`.

**In Redis, count and lock alike**, each with its own expiry. A lock that a
Redis restart forgets hands an address at most five more guesses, still
behind the per-address limit, and a lock per address is what the account row's
single `locked_until` could not hold. That column is no longer written or read.
"""

import logging
from datetime import timedelta
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import ServiceUnavailableError
from app.features.audit_logs import service as audit_logs

logger = logging.getLogger(__name__)

# Fewer than the per-address allowance: this is one account being guessed at,
# which is a narrower and more deliberate thing than ten wrong passwords from
# an office.
MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)

# How long the address is kept out of the account once locked. Long enough to
# make guessing pointless, short enough that a real HR who has mistyped five
# times is not filing a support request.
LOCKED_FOR = timedelta(minutes=15)

# What this event is called in `audit_logs`. Never reword one in use: the trail
# is read by matching on it.
LOCKED_OUT = "auth.locked_out"

# Checked for an address that has no account as well, against an id nobody
# has, so that an unknown address costs the same round trip as a known one and
# the time taken says nothing about which it was.
_NOBODY = UUID(int=0)

_UNAVAILABLE = "Sign-in is briefly unavailable. Try again shortly."

# Count one wrong password, and lock at the limit, as one step, so a burst of
# wrong passwords sent together locks once and records one lock. **Does
# nothing while already locked**: otherwise every further guess would push the
# lock out, and a fifteen-minute inconvenience would become a way to keep
# somebody out indefinitely. Replies 1 when this failure is the one that locked.
_FAIL = """
if redis.call('EXISTS', KEYS[2]) == 1 then
  return 0
end
local failures = redis.call('INCR', KEYS[1])
if redis.call('TTL', KEYS[1]) < 0 then
  redis.call('EXPIRE', KEYS[1], ARGV[2])
end
if failures >= tonumber(ARGV[1]) then
  redis.call('SET', KEYS[2], '1', 'EX', ARGV[3])
  redis.call('DEL', KEYS[1])
  return 1
end
return 0
"""


def _failures_key(hr_user_id: UUID, ip: str) -> str:
    return f"login:failures:account:{hr_user_id}:ip:{ip}"


def _lock_key(hr_user_id: UUID, ip: str) -> str:
    return f"login:locked:account:{hr_user_id}:ip:{ip}"


async def is_locked(client: Redis, hr_user_id: UUID | None, ip: str) -> bool:
    """Whether `ip` is locked out of this account. `None` for an address with
    no account, which is never locked but is asked about all the same.

    **Fails closed**, like the per-address guard in front of it: a lock that
    cannot be read is not a reason to let a password be tried.
    """
    try:
        return bool(await client.exists(_lock_key(hr_user_id or _NOBODY, ip)))
    except RedisError:
        logger.warning("lockout unavailable", extra={"event": "auth.lockout_unavailable"})
        raise ServiceUnavailableError(_UNAVAILABLE) from None


async def record_failure(
    client: Redis,
    session_factory: async_sessionmaker[AsyncSession],
    hr_user_id: UUID,
    ip: str,
) -> None:
    """Count one wrong password against this account from `ip`, and lock that
    address out of it at the limit. Nothing while it is already locked
    (`_FAIL`)."""
    try:
        locked = await client.register_script(_FAIL)(
            keys=[_failures_key(hr_user_id, ip), _lock_key(hr_user_id, ip)],
            args=[MAX_FAILURES, int(WINDOW.total_seconds()), int(LOCKED_FOR.total_seconds())],
        )
    except RedisError:
        # Same as the per-address counter: the caller is already being told
        # their password was wrong, and this must not turn that into an error.
        logger.warning("failure not counted", extra={"event": "auth.lockout_unavailable"})
        return

    if locked:
        await audit_logs.record_regardless(
            session_factory, action=LOCKED_OUT, hr_user_id=hr_user_id, ip_address=ip
        )
        logger.warning(
            "account locked for one address",
            extra={"event": LOCKED_OUT, "hrUserId": str(hr_user_id)},
        )


async def clear(client: Redis, hr_user_id: UUID, ip: str) -> None:
    """Forget the failures, and lift any lock, of this account from `ip`.

    After a sign-in that worked, so mistyping four times over a fortnight and
    getting it right in between never ends in a lock; and after a code that
    proved the address, which is what a lock waits for, so an HR locked out of
    their own account from their own address can always get back in.
    """
    try:
        await client.delete(_failures_key(hr_user_id, ip), _lock_key(hr_user_id, ip))
    except RedisError:
        logger.warning("failures not cleared", extra={"event": "auth.lockout_unavailable"})
