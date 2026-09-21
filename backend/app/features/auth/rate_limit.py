"""How often one address may get a login wrong before it has to wait.

Argon2 makes a single guess cost about 35 ms of CPU, which is a throttle of
sorts and also the problem: without a limit, a login form is a way to spend the
server's processor as fast as requests can be sent. **Failures only**, so
working normally never costs an office its allowance. The policy and its
reasoning are in backend/README.md under Rate limiting.
"""

import logging
from datetime import timedelta
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import ServiceUnavailableError, TooManyRequestsError

logger = logging.getLogger(__name__)

# Ten wrong passwords from one address in five minutes is already nobody
# typing. Generous for a person who has forgotten which password they used,
# useless to anyone working through a list.
MAX_FAILURES = 10
WINDOW = timedelta(minutes=5)

# Signing up is limited by **attempts**, not failures: every one of them costs
# an Argon2 hash whether the address was free or not, and a script working
# through a list of addresses succeeds every time — there is no failure to
# count.
#
# How many is configuration (`SIGNUP_MAX_ATTEMPTS`), unlike the login limit:
# inside compose every request from the host arrives from the Docker bridge, so
# in dev one developer testing the form spends the allowance for the machine.
# The window is not configurable — an hour is an hour either way.
SIGNUP_WINDOW = timedelta(hours=1)

# Resending is limited **per account**, not per address: the caller is signed
# in, so there is nobody to enumerate — what this stops is this API being used
# to send somebody a message every few seconds. Three is more than anyone needs
# to find an email that is already in their inbox.
MAX_RESENDS = 3
RESEND_WINDOW = timedelta(hours=1)

_REFUSED = "Too many attempts. Try again shortly."

# What the caller is told when the counters cannot be read. Deliberately the
# same shape of answer as any other outage, and deliberately not a login.
_CANNOT_CHECK = "Sign-in is briefly unavailable. Try again shortly."


def _login_key(ip: str) -> str:
    return f"login:failures:{ip}"


def _signup_key(ip: str) -> str:
    return f"signup:attempts:{ip}"


def _resend_key(hr_user_id: UUID) -> str:
    return f"verification:resends:{hr_user_id}"


async def guard(client: Redis, ip: str) -> None:
    """Refuse before a password is checked, so a blocked address costs no Argon2."""
    await _guard(client, _login_key(ip), MAX_FAILURES, "auth.rate_limited")


async def record_failure(client: Redis, ip: str) -> None:
    """Count one wrong password against the address it came from."""
    await _count(client, _login_key(ip), WINDOW)


async def guard_signup(client: Redis, ip: str, max_attempts: int) -> None:
    """Refuse before an account is made, so a blocked address costs no Argon2."""
    await _guard(client, _signup_key(ip), max_attempts, "auth.signup_rate_limited")


async def guard_resend(client: Redis, hr_user_id: UUID) -> None:
    """Refuse before another email is sent, so the allowance is what limits the
    messages rather than what limits the database reads."""
    await _guard(client, _resend_key(hr_user_id), MAX_RESENDS, "auth.resend_rate_limited")


async def record_resend(client: Redis, hr_user_id: UUID) -> None:
    """Count one request, sent or not.

    An account that is already verified costs an attempt too: otherwise asking
    repeatedly for an account in that state is free, and free is what makes a
    limit worth nothing.
    """
    await _count(client, _resend_key(hr_user_id), RESEND_WINDOW)


async def record_signup(client: Redis, ip: str) -> None:
    """Count one signup attempt, taken address or not.

    Counted **before** the outcome is known, and regardless of it: counting
    only successes would let someone probe addresses for free, and that is the
    same enumeration the silent response exists to prevent.
    """
    await _count(client, _signup_key(ip), SIGNUP_WINDOW)


async def _guard(client: Redis, key: str, limit: int, event: str) -> None:
    """**Fails closed**: an attempt that cannot be counted is the one this
    exists to stop, so an unreachable Redis is a 503 rather than a way in."""
    try:
        used = await client.get(key)
        if used is None or int(used) < limit:
            return
        retry_after = await client.ttl(key)
    except RedisError:
        logger.warning("rate limit unavailable", extra={"event": "auth.rate_limit_unavailable"})
        raise ServiceUnavailableError(_CANNOT_CHECK) from None

    logger.warning("rate limited", extra={"event": event})
    # A TTL can come back as -1 (no expiry set) or -2 (key gone) in the moment
    # between the two calls; either way the client is told to wait a second
    # rather than handed a negative number.
    raise TooManyRequestsError(_REFUSED, retry_after=max(retry_after, 1))


async def _count(client: Redis, key: str, window: timedelta) -> None:
    """`nx=True` sets the window once, on the first one counted, rather than
    sliding it forward with every attempt.

    What cannot be counted is logged and swallowed: the caller is already
    getting the answer their request earned, and turning a counter's outage
    into a 503 would say so.
    """
    try:
        async with client.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, window, nx=True)
            await pipe.execute()
    except RedisError:
        logger.warning("not counted", extra={"event": "auth.rate_limit_unavailable"})
