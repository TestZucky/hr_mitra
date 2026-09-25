"""The emailed code an owner types after their password (T41a, D22).

Keyed by a random challenge id, which the browser holds between the two
steps; `one_time_code` is the mechanism.
"""

import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from redis.asyncio import Redis

from app.features.auth import one_time_code

# Long enough to find an email and type six digits, short enough that a code
# sitting in an inbox tomorrow opens nothing.
LIFETIME = timedelta(minutes=10)

MAX_ATTEMPTS = one_time_code.MAX_ATTEMPTS


def _key(challenge_id: str) -> str:
    return f"auth:sign-in-code:{challenge_id}"


async def issue(client: Redis, hr_user_id: UUID) -> tuple[str, str]:
    """A new challenge for this account: its id, which the browser holds, and
    the code, which only goes by email."""
    challenge_id = secrets.token_urlsafe(24)
    code = one_time_code.new()
    await one_time_code.store(
        client, _key(challenge_id), code, LIFETIME, hr_user_id=str(hr_user_id)
    )
    return challenge_id, code


async def discard(client: Redis, challenge_id: str) -> None:
    """Forget a challenge whose code could not be sent."""
    await one_time_code.forget(client, _key(challenge_id))


@dataclass(frozen=True, slots=True)
class Redeemed:
    """What a typed code turned out to be. `hr_user_id` is whose challenge it
    was, when there was one — the audit trail wants it either way."""

    hr_user_id: UUID | None
    accepted: bool


async def redeem(client: Redis, challenge_id: str, code: str) -> Redeemed:
    stored, accepted = await one_time_code.redeem(client, _key(challenge_id), code)
    return Redeemed(
        hr_user_id=UUID(stored["hr_user_id"]) if stored else None,
        accepted=accepted,
    )
