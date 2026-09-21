"""Signing in: the rules, with no idea that HTTP exists.

The whole job is to answer one question — does this email and password open a
session — and to answer it the same way, in the same time, whether the address
is unknown, the password is wrong, or the account has no password at all.
"""

import logging
import secrets

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import UnauthenticatedError
from app.features.auth import rate_limit
from app.features.hr_users import service as hr_users
from app.features.hr_users.passwords import hash_password, verify_password
from app.features.sessions import service as sessions

logger = logging.getLogger(__name__)

# What gets checked when there is no real hash to check against. Hashing a
# value nobody can produce means an unknown address costs exactly what a known
# one does — the comparison always fails, and it fails after the same work.
# Built at import rather than pasted in as a literal, so it cannot be a hash
# somebody once knew the input to.
_NO_SUCH_PASSWORD = hash_password(secrets.token_urlsafe(32))

# One message for every way of failing. The client is told nothing it could use
# to find out which addresses have accounts.
_REFUSED = "Email or password is incorrect."


async def sign_in(db: AsyncSession, client: Redis, ip: str, email: str, password: str) -> str:
    """Check the credentials and open a session; returns its token.

    Raises `UnauthenticatedError` for an unknown address, a wrong password and
    an account without one alike — same response, and the same Argon2 work
    behind it, because the time taken is an answer too. Raises
    `TooManyRequestsError` before any of that when `ip` has spent its
    allowance, so a blocked address costs no hashing.
    """
    await rate_limit.guard(client, ip)

    credentials = await hr_users.credentials_for(db, email)
    stored = credentials.password_hash if credentials else None

    # Deliberately not short-circuited: the verify runs before anything is
    # decided, so the unknown-address path cannot return early and, by being
    # quick about it, say that the address is free.
    matched = verify_password(stored or _NO_SUCH_PASSWORD, password)
    if credentials is None or stored is None or not matched:
        await rate_limit.record_failure(client, ip)
        raise UnauthenticatedError(_REFUSED)

    token = await sessions.start(db, credentials.hr_user_id)
    # The id, never the address: a log line is not the place for an email.
    logger.info(
        "signed in", extra={"event": "auth.signed_in", "hrUserId": str(credentials.hr_user_id)}
    )
    return token
