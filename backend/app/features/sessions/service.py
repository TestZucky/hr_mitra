"""What a sign-in session means: starting one, checking one, ending one.

Server-side by design (D4). The alternative, a signed token the server does
not remember, cannot be taken back, so a sign-out would be the browser
promising to forget, and a stolen token would stay good until it expired.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.sessions import repository

# Long enough that an HR is not signed out mid-week, short enough that an
# abandoned session on a shared laptop does not stay good for a month.
SESSION_LIFETIME = timedelta(days=14)

# 256 bits from the OS. The token is never guessed, it is stolen or it is not,
# which is what lets the stored hash below be a fast one.
TOKEN_BYTES = 32


def _hash(token: str) -> bytes:
    """SHA-256, deliberately **not** Argon2.

    A password is short, human-chosen and worth grinding through billions of
    guesses, so hashing it has to be slow. A session token is 256 random bits:
    nobody is guessing it, and a slow hash would only add its cost to every
    single authenticated request.
    """
    return hashlib.sha256(token.encode()).digest()


@dataclass(frozen=True, slots=True)
class Caller:
    """Who a live session signs in as, and whether it was opened through the
    emailed code as well as the password (D22)."""

    hr_user_id: UUID
    second_factor: bool


async def start(db: AsyncSession, hr_user_id: UUID, *, second_factor: bool = False) -> str:
    """Open a session and return its token, the one moment it is readable.

    Only the hash is written, so this return value is the only copy: hand it to
    the caller, and never log it. `second_factor` says the emailed code was
    checked too, which only `auth.complete_sign_in` can say.
    """
    token = secrets.token_urlsafe(TOKEN_BYTES)
    await repository.insert(
        db,
        hr_user_id=hr_user_id,
        token_hash=_hash(token),
        # The app's clock rather than the database's, so that it is the same
        # clock this is compared against in `authenticate` below.
        expires_at=datetime.now(UTC) + SESSION_LIFETIME,
        second_factor=second_factor,
    )
    return token


async def authenticate(db: AsyncSession, token: str) -> Caller | None:
    """Who this token signs in as, or `None`.

    Unknown, expired and revoked are one answer on purpose: none of them is
    something the holder of a bad token should be able to tell apart, and all
    three mean the same thing to the caller, sign in again.
    """
    session = await repository.get_by_token_hash(db, _hash(token))
    if session is None or session.revoked_at is not None:
        return None
    if session.expires_at <= datetime.now(UTC):
        return None
    return Caller(session.hr_user_id, session.second_factor)


async def revoke_all(
    db: AsyncSession, hr_user_id: UUID, *, except_token: str | None = None
) -> None:
    """End every session of this HR, on every device, except `except_token`'s.

    For a password that has just changed: whoever knew the old one may have a
    session open, and a new password that leaves it working has changed
    nothing for them.
    """
    keep = _hash(except_token) if except_token else None
    await repository.revoke_all_for(db, hr_user_id, datetime.now(UTC), keep=keep)


async def revoke(db: AsyncSession, token: str) -> None:
    """End a session, server-side. What signing out actually does.

    Idempotent, and quiet about a token it does not know: signing out is not a
    place to tell anyone whether a token was real.
    """
    await repository.revoke(db, _hash(token), datetime.now(UTC))
