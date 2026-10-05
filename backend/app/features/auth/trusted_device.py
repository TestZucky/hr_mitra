"""The browsers an HR has said to remember, so a sign-in there needs only the
password (2026-10-05).

A right password on a browser that is not on this list gets an emailed code
first, the owner's second step (D22) for everybody, so a password that has
leaked opens nothing on its own. "Remember this device" on the code screen puts
the browser here for `LIFETIME`.

**In Redis, beside the codes**, for the reason they are there: written once,
looked up on sign-in, and forgotten by expiry. Losing it costs one more code
on each browser, never an open door.

**The cookie holds a random token, Redis only its SHA-256**, so a Redis dump
lists no working token. Each token names the one account it was issued to, so
a second HR signing in on the same browser is asked for their own code.

**Every token of an account is also in a set**, which is how a password change
or reset forgets them all (`forget_all`): whoever learnt the old password may
have had a browser remembered with it.
"""

import hashlib
import secrets
from datetime import timedelta
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import ServiceUnavailableError

# A month: an HR on their own laptop sees a code about once a month, and a
# browser nobody uses any more stops being trusted on its own.
LIFETIME = timedelta(days=30)

# 256 bits, like the session token: never guessed, only stolen or not.
TOKEN_BYTES = 32

_UNAVAILABLE = "This is briefly unavailable. Try again shortly."


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _key(digest: str) -> str:
    return f"auth:trusted-device:{digest}"


def _account_key(hr_user_id: UUID) -> str:
    return f"auth:trusted-devices:{hr_user_id}"


async def remember(client: Redis, hr_user_id: UUID) -> str:
    """Trust a new browser for this account; returns the token for its cookie."""
    token = secrets.token_urlsafe(TOKEN_BYTES)
    digest = _digest(token)
    try:
        async with client.pipeline(transaction=True) as pipe:
            pipe.set(_key(digest), str(hr_user_id), ex=LIFETIME)
            pipe.sadd(_account_key(hr_user_id), digest)
            # The set outlives none of its members by more than this.
            pipe.expire(_account_key(hr_user_id), LIFETIME)
            await pipe.execute()
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None
    return token


async def is_trusted(client: Redis, token: str | None, hr_user_id: UUID) -> bool:
    """Whether the browser presenting `token` was remembered for this account."""
    if not token:
        return False
    try:
        owner = await client.get(_key(_digest(token)))
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None
    return owner == str(hr_user_id)


async def forget_all(client: Redis, hr_user_id: UUID) -> None:
    """Stop trusting every browser of this account."""
    try:
        # The client decodes replies to text (`app/core/redis.py`).
        digests: set[str] = await client.smembers(_account_key(hr_user_id))  # type: ignore[assignment]
        async with client.pipeline(transaction=True) as pipe:
            for digest in digests:
                pipe.delete(_key(digest))
            pipe.delete(_account_key(hr_user_id))
            await pipe.execute()
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None
