"""How often one address may get a login wrong before it has to wait.

Argon2 makes a single guess cost about 35 ms of CPU, which is a throttle of
sorts and also the problem: without a limit, a login form is a way to spend the
server's processor as fast as requests can be sent. **Failures only**, so
working normally never costs an office its allowance. The policy and its
reasoning are in backend/README.md under Rate limiting.
"""

import logging
from datetime import timedelta

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import ServiceUnavailableError, TooManyRequestsError

logger = logging.getLogger(__name__)

# Ten wrong passwords from one address in five minutes is already nobody
# typing. Generous for a person who has forgotten which password they used,
# useless to anyone working through a list.
MAX_FAILURES = 10
WINDOW = timedelta(minutes=5)

_REFUSED = "Too many sign-in attempts. Try again shortly."

# What the caller is told when the counters cannot be read. Deliberately the
# same shape of answer as any other outage, and deliberately not a login.
_CANNOT_CHECK = "Sign-in is briefly unavailable. Try again shortly."


def _key(ip: str) -> str:
    return f"login:failures:{ip}"


async def guard(client: Redis, ip: str) -> None:
    """Refuse before a password is checked, so a blocked address costs no Argon2.

    **Fails closed**: an attempt that cannot be counted is the one this exists
    to stop, so an unreachable Redis is a 503 rather than a login.
    """
    try:
        failures = await client.get(_key(ip))
        if failures is None or int(failures) < MAX_FAILURES:
            return
        retry_after = await client.ttl(_key(ip))
    except RedisError:
        logger.warning("rate limit unavailable", extra={"event": "auth.rate_limit_unavailable"})
        raise ServiceUnavailableError(_CANNOT_CHECK) from None

    logger.warning("sign-in rate limited", extra={"event": "auth.rate_limited"})
    # A TTL can come back as -1 (no expiry set) or -2 (key gone) in the moment
    # between the two calls; either way the client is told to wait a second
    # rather than handed a negative number.
    raise TooManyRequestsError(_REFUSED, retry_after=max(retry_after, 1))


async def record_failure(client: Redis, ip: str) -> None:
    """Count one wrong password against the address it came from.

    `nx=True` sets the window once, on the first failure, rather than sliding
    it forward with every attempt.

    A failure that cannot be recorded is logged and swallowed: the caller is
    already being told their password was wrong, and turning that into a 503
    would say the counter, not the password, was the problem.
    """
    key = _key(ip)
    try:
        async with client.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, WINDOW, nx=True)
            await pipe.execute()
    except RedisError:
        logger.warning("failure not counted", extra={"event": "auth.rate_limit_unavailable"})
