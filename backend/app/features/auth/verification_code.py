"""The code that confirms an address at signup (D4, revised 2026-09-25).

Keyed by the account, so there is at most one live code per HR: asking for a
new one replaces the old. `one_time_code` is the mechanism.
"""

from datetime import timedelta
from uuid import UUID, uuid4

from redis.asyncio import Redis

from app.features.auth import one_time_code

# Longer than an owner's sign-in code: somebody who has just signed up may take
# a while to get to their inbox, and "send a new code" is one click after it.
LIFETIME = timedelta(minutes=30)


def _key(hr_user_id: UUID) -> str:
    return f"auth:verify-code:{hr_user_id}"


async def issue(client: Redis, hr_user_id: UUID) -> str:
    """A new code for this account, replacing any it had."""
    code = one_time_code.new()
    await one_time_code.store(client, _key(hr_user_id), code, LIFETIME)
    return code


async def redeem(client: Redis, hr_user_id: UUID | None, code: str) -> bool:
    """Whether `code` is this account's live code — once.

    `None` for an address nobody has: the lookup still happens, against a key
    that cannot exist, so an unknown address costs the same round trip as a
    known one and the answer takes the same time either way.
    """
    _, accepted = await one_time_code.redeem(client, _key(hr_user_id or uuid4()), code)
    return accepted
