"""The code that confirms an address at signup (D4, revised 2026-09-27).

**Keyed by the address, not by an account**, because there is no account
until the code comes back: signing up only asks for a code, and confirming it
is what creates the account, with the password typed by whoever confirmed. A
signup that is never confirmed leaves nothing behind but these two keys, which
expire on their own. That is what stops somebody claiming an address they do
not read: before 2026-09-27 the account was made at signup with the claimant's
password, and the real owner confirming the address handed it to them.

At most one live code per address: asking for a new one replaces the old.
`one_time_code` is the mechanism. The address is hashed into the key, so a
Redis dump does not read out who is signing up.
"""

import hashlib
from datetime import timedelta

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import ServiceUnavailableError
from app.features.auth import one_time_code

# Longer than an owner's sign-in code: somebody who has just signed up may take
# a while to get to their inbox, and "send a new code" is one click after it.
LIFETIME = timedelta(minutes=30)

# How long "somebody asked to sign up with this address" is remembered, so
# "Send a new code" still works for a person who comes back after the code ran
# out. Past it, they sign up again.
PENDING_FOR = timedelta(days=1)

_UNAVAILABLE = "This is briefly unavailable. Try again shortly."


def _address(email: str) -> str:
    """The address as a key: case-folded, as the database compares it, then
    hashed."""
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


def _key(email: str) -> str:
    return f"auth:verify-code:{_address(email)}"


def _pending_key(email: str) -> str:
    return f"auth:signup-pending:{_address(email)}"


async def issue(client: Redis, email: str) -> str:
    """A new code for this address, replacing any it had."""
    code = one_time_code.new()
    await one_time_code.store(client, _key(email), code, LIFETIME)
    return code


async def redeem(client: Redis, email: str, code: str) -> bool:
    """Whether `code` is this address's live code, once."""
    _, accepted = await one_time_code.redeem(client, _key(email), code)
    return accepted


async def mark_pending(client: Redis, email: str) -> None:
    """Remember that somebody asked to sign up with this address."""
    try:
        await client.set(_pending_key(email), "1", ex=PENDING_FOR)
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None


async def is_pending(client: Redis, email: str) -> bool:
    try:
        return bool(await client.exists(_pending_key(email)))
    except RedisError:
        raise ServiceUnavailableError(_UNAVAILABLE) from None


async def clear_pending(client: Redis, email: str) -> None:
    await one_time_code.forget(client, _pending_key(email))
