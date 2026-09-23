"""Counting what a caller has done lately, and refusing when it is too much.

Moved here from `auth` in T29.2, when a second feature needed it. The mechanism
is the same one T06.3 wrote for login and signup — a counter per key with a
window set once — and what each feature decides is its *policy*: what to count,
how many, and over how long.

**Two dimensions on anything a signed-in caller can spend money with.** Per
account alone is not a limit while signup is open (D10), because another
account is free. Per IP alone is not one either, because an account can be
driven from anywhere. Together they bound both, and the existing per-IP limit
on signup is what stops the first being escaped cheaply.

**Fails closed on the guard, open on the count.** A request that cannot be
checked is the one this exists to stop, so an unreachable Redis refuses; a
request that cannot be *counted* has already earned its answer, and turning a
counter's outage into a 503 would say otherwise. That asymmetry is T06.3's and
is kept deliberately.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import ServiceUnavailableError, TooManyRequestsError

logger = logging.getLogger(__name__)

REFUSED = "Too many requests. Try again shortly."

# Said when the counters cannot be read. The same shape of answer as any other
# outage, and deliberately not the thing the caller asked for.
CANNOT_CHECK = "This is briefly unavailable. Try again shortly."


@dataclass(frozen=True)
class Limit:
    """One allowance on one action, in both dimensions.

    `name` becomes the key prefix, so it is part of the data in Redis: renaming
    one resets everybody's counter, which is harmless and worth knowing.

    `per_ip` is the looser of the two on purpose. It is a backstop against one
    machine driving many accounts, not the number a single honest caller is
    measured by — and in dev every request arrives from the Docker bridge, so a
    tight per-IP limit would be one developer spending the whole machine's
    allowance.
    """

    name: str
    per_account: int
    per_ip: int
    window: timedelta


async def guard(client: Redis, limit: Limit, *, hr_user_id: UUID, ip: str) -> None:
    """Refuse before the expensive part, so a blocked caller costs nothing.

    The account is checked first: it is the tighter limit and the one a caller
    can do something about, so it is the one whose `Retry-After` they get.
    """
    await check(client, f"{limit.name}:acct:{hr_user_id}", limit.per_account, limit.name)
    await check(client, f"{limit.name}:ip:{ip}", limit.per_ip, limit.name)


async def record(client: Redis, limit: Limit, *, hr_user_id: UUID, ip: str) -> None:
    """Count one request against both dimensions, whatever it goes on to do."""
    await count(client, f"{limit.name}:acct:{hr_user_id}", limit.window)
    await count(client, f"{limit.name}:ip:{ip}", limit.window)


async def check(
    client: Redis,
    key: str,
    quota: int,
    event: str,
    *,
    refused: str = REFUSED,
    unavailable: str = CANNOT_CHECK,
) -> None:
    """**Fails closed**: an attempt that cannot be counted is the one this
    exists to stop, so an unreachable Redis is a 503 rather than a way in.

    Both messages are arguments because what a caller should be told depends on
    what they were doing. `auth` says "sign-in is briefly unavailable", which
    is the sentence a person on a login form needs; a generic one here would
    have quietly reworded it on the way past.
    """
    try:
        used = await client.get(key)
        if used is None or int(used) < quota:
            return
        retry_after = await client.ttl(key)
    except RedisError:
        logger.warning("rate limit unavailable", extra={"event": "rate_limit.unavailable"})
        raise ServiceUnavailableError(unavailable) from None

    logger.warning("rate limited", extra={"event": "rate_limit.refused", "limit": event})
    # A TTL can come back as -1 (no expiry) or -2 (key gone) in the moment
    # between the two calls; either way the client is told to wait a second
    # rather than handed a negative number.
    raise TooManyRequestsError(refused, retry_after=max(retry_after, 1))


async def count(client: Redis, key: str, window: timedelta) -> None:
    """`nx=True` sets the window once, on the first one counted, rather than
    sliding it forward with every attempt.

    What cannot be counted is logged and swallowed, for the reason in the
    module docstring.
    """
    try:
        async with client.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, window, nx=True)
            await pipe.execute()
    except RedisError:
        logger.warning("not counted", extra={"event": "rate_limit.unavailable"})
