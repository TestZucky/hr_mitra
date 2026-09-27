"""Counting what a caller has done lately, and refusing when it is too much.

Moved here from `auth` in T29.2, when a second feature needed it. The mechanism
is the same one T06.3 wrote for login and signup, a counter per key with a
window set once, and what each feature decides is its *policy*: what to count,
how many, and over how long.

**Two dimensions on anything a signed-in caller can spend money with.** Per
account alone is not a limit while signup is open (D10), because another
account is free. Per IP alone is not one either, because an account can be
driven from anywhere. Together they bound both, and the existing per-IP limit
on signup is what stops the first being escaped cheaply.

**Checked and counted in one step, inside Redis** (`take`). Reading the counter
first and adding to it later let a burst of requests sent together all read the
same number and all get through, however low the limit. Now each request claims
its place in the allowance before it does anything, and a claim past the limit
is refused. A caller that counts only some outcomes, a wrong password but not a
right one, claims a place all the same and hands it back (`give_back`) when the
outcome turns out not to count.

**Fails closed on the claim, open on the giving back.** A request that cannot
be counted is the one this exists to stop, so an unreachable Redis refuses; a
place that cannot be handed back leaves the caller one place short, which is
the safe way round, and turning a counter's outage into a 503 at that point
would blame the wrong thing. That asymmetry is T06.3's and is kept
deliberately.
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

# Claim one place in the allowance, or refuse, as one step. The window is set
# on the first place claimed and never slid forward; a key somehow left without
# an expiry gets one too. **A refusal claims nothing**, so a caller who keeps
# knocking does not push their own wait further out.
#
# Replies `{1, 0}` when claimed, `{0, ttl}` when refused.
_TAKE = """
local used = tonumber(redis.call('GET', KEYS[1]) or '0')
if used >= tonumber(ARGV[1]) then
  return {0, redis.call('TTL', KEYS[1])}
end
redis.call('INCR', KEYS[1])
if redis.call('TTL', KEYS[1]) < 0 then
  redis.call('EXPIRE', KEYS[1], ARGV[2])
end
return {1, 0}
"""

# Hand one place back, never below nothing, and never bringing back a key that
# has already expired, which would be a counter with no window.
_GIVE_BACK = """
if tonumber(redis.call('GET', KEYS[1]) or '0') > 0 then
  redis.call('DECR', KEYS[1])
end
return 0
"""


@dataclass(frozen=True)
class Limit:
    """One allowance on one action, in both dimensions.

    `name` becomes the key prefix, so it is part of the data in Redis: renaming
    one resets everybody's counter, which is harmless and worth knowing.

    `per_ip` is the looser of the two on purpose. It is a backstop against one
    machine driving many accounts, not the number a single honest caller is
    measured by, and in dev every request arrives from the Docker bridge, so a
    tight per-IP limit would be one developer spending the whole machine's
    allowance.
    """

    name: str
    per_account: int
    per_ip: int
    window: timedelta


async def guard(client: Redis, limit: Limit, *, hr_user_id: UUID, ip: str) -> None:
    """Count one request against both dimensions, or refuse it, before the
    expensive part, so a blocked caller costs nothing. Counted whatever the
    request goes on to do.

    The account is checked first: it is the tighter limit and the one a caller
    can do something about, so it is the one whose `Retry-After` they get. A
    request the IP then refuses hands the account its place back, since it did
    nothing.
    """
    account = f"{limit.name}:acct:{hr_user_id}"
    await take(client, account, limit.per_account, limit.window, limit.name)
    try:
        await take(client, f"{limit.name}:ip:{ip}", limit.per_ip, limit.window, limit.name)
    except TooManyRequestsError:
        await give_back(client, account)
        raise


async def take(
    client: Redis,
    key: str,
    quota: int,
    window: timedelta,
    event: str,
    *,
    refused: str = REFUSED,
    unavailable: str = CANNOT_CHECK,
) -> None:
    """Claim one of `quota` places under `key`, in a window of `window` that
    starts at the first one, or raise `TooManyRequestsError`.

    **Fails closed**: an attempt that cannot be counted is the one this
    exists to stop, so an unreachable Redis is a 503 rather than a way in.

    Both messages are arguments because what a caller should be told depends on
    what they were doing. `auth` says "sign-in is briefly unavailable", which
    is the sentence a person on a login form needs; a generic one here would
    have quietly reworded it on the way past.
    """
    try:
        claimed, retry_after = await client.register_script(_TAKE)(
            keys=[key], args=[quota, int(window.total_seconds())]
        )
    except RedisError:
        logger.warning("rate limit unavailable", extra={"event": "rate_limit.unavailable"})
        raise ServiceUnavailableError(unavailable) from None
    if claimed:
        return

    logger.warning("rate limited", extra={"event": "rate_limit.refused", "limit": event})
    # A TTL can come back as -1 (no expiry) or -2 (key gone); either way the
    # client is told to wait a second rather than handed a negative number.
    raise TooManyRequestsError(refused, retry_after=max(int(retry_after), 1))


async def give_back(client: Redis, key: str) -> None:
    """Return a place `take` claimed, for a request that turned out not to be
    the kind that is counted.

    What cannot be given back is logged and swallowed, for the reason in the
    module docstring.
    """
    try:
        await client.register_script(_GIVE_BACK)(keys=[key])
    except RedisError:
        logger.warning("not given back", extra={"event": "rate_limit.unavailable"})
