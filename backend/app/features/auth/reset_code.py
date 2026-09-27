"""The code that lets somebody who forgot their password set a new one.

Keyed by the address, like the signup code, and in its own key space so a code
sent for one purpose can never be typed for the other. At most one live code
per address: asking again replaces it. `one_time_code` is the mechanism.
"""

import hashlib
from datetime import timedelta

from redis.asyncio import Redis

from app.features.auth import one_time_code

# Shorter than a signup code: this one opens an existing account, and anybody
# asking for it is at their inbox already.
LIFETIME = timedelta(minutes=15)


def _key(email: str) -> str:
    address = hashlib.sha256(email.strip().lower().encode()).hexdigest()
    return f"auth:reset-code:{address}"


async def issue(client: Redis, email: str) -> str:
    """A new code for this address, replacing any it had."""
    code = one_time_code.new()
    await one_time_code.store(client, _key(email), code, LIFETIME)
    return code


async def redeem(client: Redis, email: str, code: str) -> bool:
    """Whether `code` is this address's live reset code, once."""
    _, accepted = await one_time_code.redeem(client, _key(email), code)
    return accepted
