"""The emailed code an owner types after their password (T41a, D22).

**In Redis, not the database**: a code lives ten minutes and is never read
again, which is what Redis is for here already — the rate limits and lockouts.
Nothing about it needs to survive a restart; an owner whose code is lost signs
in again and gets a new one.

**The code is kept hashed.** Six digits is a small space, so the hash is not
what protects it — the attempt limit and the lifetime are — but a Redis dump
should not read out a working code either.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import ServiceUnavailableError

# Long enough to find an email and type six digits, short enough that a code
# sitting in an inbox tomorrow opens nothing.
LIFETIME = timedelta(minutes=10)

# Wrong codes one challenge takes before it is gone. Six digits and five tries
# is a one-in-two-hundred-thousand guess, and a new challenge costs a password.
MAX_ATTEMPTS = 5

DIGITS = 6

_UNAVAILABLE = "Sign-in is briefly unavailable. Try again shortly."


def _key(challenge_id: str) -> str:
    return f"auth:sign-in-code:{challenge_id}"


def _digest(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


async def issue(client: Redis, hr_user_id: UUID) -> tuple[str, str]:
    """A new challenge for this account: its id, which the browser holds, and
    the code, which only goes by email."""
    challenge_id = secrets.token_urlsafe(24)
    code = f"{secrets.randbelow(10**DIGITS):0{DIGITS}d}"
    try:
        await client.hset(
            _key(challenge_id),
            mapping={"hr_user_id": str(hr_user_id), "code": _digest(code), "attempts": 0},
        )
        await client.expire(_key(challenge_id), LIFETIME)
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None
    return challenge_id, code


async def discard(client: Redis, challenge_id: str) -> None:
    """Forget a challenge whose code could not be sent."""
    try:
        await client.delete(_key(challenge_id))
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None


@dataclass(frozen=True, slots=True)
class Redeemed:
    """What a typed code turned out to be. `hr_user_id` is whose challenge it
    was, when there was one — the audit trail wants it either way."""

    hr_user_id: UUID | None
    accepted: bool


async def redeem(client: Redis, challenge_id: str, code: str) -> Redeemed:
    """Accept the code once, or count it wrong.

    **Once**: the key is deleted to accept, and only the request whose delete
    removed it wins — two tabs sending the same code open one session, not two.
    A challenge that has run out of attempts is deleted on the last wrong one.
    """
    key = _key(challenge_id)
    try:
        # The client decodes replies to text (`app/core/redis.py`); redis-py's
        # stubs cannot know that, so it is said here once.
        stored: dict[str, str] = await client.hgetall(key)  # type: ignore[assignment]
        if not stored:
            return Redeemed(hr_user_id=None, accepted=False)
        hr_user_id = UUID(stored["hr_user_id"])
        if hmac.compare_digest(stored["code"], _digest(code)):
            return Redeemed(hr_user_id=hr_user_id, accepted=await client.delete(key) == 1)
        if await client.hincrby(key, "attempts", 1) >= MAX_ATTEMPTS:
            await client.delete(key)
        return Redeemed(hr_user_id=hr_user_id, accepted=False)
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None
