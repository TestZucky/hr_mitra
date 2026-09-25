"""Six digits, emailed, kept hashed in Redis for a few minutes, good once.

What the two codes in the product have in common (D4, D22): confirming an
address at signup, and an owner's second step at sign-in. What differs — how
long each lives, and what the key is — belongs to each; this is the mechanism.

**In Redis, not the database**: a code is written once, read once and then
forgotten, which is what Redis already does here for the rate limits and
lockouts. Nothing about it needs to survive a restart — a code that is lost is
asked for again. **Every API instance shares it**, which is what lets a code
issued by one be accepted by another behind the load balancer.

**Kept hashed.** Six digits is a small space, so the hash is not what protects
a code — the attempt limit and the lifetime are — but a Redis dump should not
read out a working one either.
"""

import hashlib
import hmac
import secrets
from datetime import timedelta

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

    **Replaces** whatever was there, attempts included, in one transaction — so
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


async def redeem(client: Redis, key: str, code: str) -> tuple[dict[str, str] | None, bool]:
    """What was stored beside the code (or `None` if nothing was), and whether
    `code` was it.

    **Accepted once**: the key is deleted to accept, and only the request whose
    delete removed it wins — two tabs sending the same code succeed once, not
    twice. The last wrong attempt deletes the key.
    """
    try:
        # The client decodes replies to text (`app/core/redis.py`); redis-py's
        # stubs cannot know that, so it is said here once.
        stored: dict[str, str] = await client.hgetall(key)  # type: ignore[assignment]
        if not stored:
            return None, False
        if hmac.compare_digest(stored["code"], _digest(code)):
            return stored, await client.delete(key) == 1
        if await client.hincrby(key, "attempts", 1) >= MAX_ATTEMPTS:
            await client.delete(key)
        return stored, False
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None
