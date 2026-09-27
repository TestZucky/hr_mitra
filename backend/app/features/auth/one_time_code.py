"""Six digits, emailed, kept hashed in Redis for a few minutes, good once.

What the two codes in the product have in common (D4, D22): confirming an
address at signup, and an owner's second step at sign-in. What differs, how
long each lives, and what the key is, belongs to each; this is the mechanism.

**In Redis, not the database**: a code is written once, read once and then
forgotten, which is what Redis already does here for the rate limits and
lockouts. Nothing about it needs to survive a restart, a code that is lost is
asked for again. **Every API instance shares it**, which is what lets a code
issued by one be accepted by another behind the load balancer.

**Kept hashed.** Six digits is a small space, so the hash is not what protects
a code, the attempt limit and the lifetime are, but a Redis dump should not
read out a working one either.
"""

import hashlib
import secrets
from datetime import timedelta
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import ServiceUnavailableError

DIGITS = 6

# Wrong codes one code takes before it is gone. Six digits and five tries is a
# one-in-two-hundred-thousand guess, and getting another costs a password or a
# rate-limited resend.
MAX_ATTEMPTS = 5

_UNAVAILABLE = "This is briefly unavailable. Try again shortly."


def new() -> str:
    """Six digits from the OS's randomness, leading zeros kept."""
    return f"{secrets.randbelow(10**DIGITS):0{DIGITS}d}"


def _digest(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


async def store(client: Redis, key: str, code: str, lifetime: timedelta, **fields: str) -> None:
    """Keep `code` under `key` for `lifetime`, with `fields` beside it.

    **Replaces** whatever was there, attempts included, in one transaction, so
    asking for a new code both invalidates the old one and gives the new one
    its full five tries.
    """
    try:
        async with client.pipeline(transaction=True) as pipe:
            pipe.delete(key)
            mapping: dict[str | bytes, str | bytes] = {"code": _digest(code), "attempts": "0"}
            mapping.update(fields)
            pipe.hset(key, mapping=mapping)  # type: ignore[arg-type]
            pipe.expire(key, lifetime)
            await pipe.execute()
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None


async def forget(client: Redis, key: str) -> None:
    try:
        await client.delete(key)
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None


# **Check, compare, count and delete as one step, inside Redis.** Done as
# separate round trips, a burst of wrong guesses sent at once all read the
# same "attempts: 0" and each got its try, far more than `MAX_ATTEMPTS`
# between them; and a wrong guess whose count landed after the key was deleted
# brought it back as a hash with no code and no expiry. A script runs with
# nothing else in between, so neither can happen.
#
# The comparison is of two SHA-256 digests, never of the code itself, so how
# long it takes can say nothing about the six digits. A hash with no `code` is
# no code at all, and is removed so it cannot linger without an expiry.
#
# Replies: `{0}` nothing stored, `{1, fields}` accepted, `{2, fields}` wrong.
_REDEEM = """
local stored = redis.call('HGETALL', KEYS[1])
local code = nil
for i = 1, #stored, 2 do
  if stored[i] == 'code' then code = stored[i + 1] end
end
if code == nil then
  redis.call('DEL', KEYS[1])
  return {0}
end
if code == ARGV[1] then
  redis.call('DEL', KEYS[1])
  return {1, stored}
end
if redis.call('HINCRBY', KEYS[1], 'attempts', 1) >= tonumber(ARGV[2]) then
  redis.call('DEL', KEYS[1])
end
return {2, stored}
"""

_ACCEPTED = 1


async def redeem(client: Redis, key: str, code: str) -> tuple[dict[str, str] | None, bool]:
    """What was stored beside the code (or `None` if nothing was), and whether
    `code` was it.

    **Accepted once**: the key is deleted in the same step that accepts it, so
    two tabs sending the same code succeed once, not twice. The last wrong
    attempt deletes the key, and **however many guesses arrive together, no
    more than `MAX_ATTEMPTS` of them are ever compared** (`_REDEEM`).
    """
    try:
        # The client decodes replies to text (`app/core/redis.py`), and a
        # script's reply is untyped, so what comes back is said here once.
        reply: list[Any] = await client.register_script(_REDEEM)(
            keys=[key], args=[_digest(code), MAX_ATTEMPTS]
        )
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None
    if len(reply) == 1:
        return None, False
    outcome, flat = reply
    stored = dict(zip(flat[::2], flat[1::2], strict=True))
    return stored, outcome == _ACCEPTED
