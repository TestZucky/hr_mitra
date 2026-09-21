"""Signing in: the rules, with no idea that HTTP exists.

The whole job is to answer one question — does this email and password open a
session — and to answer it the same way, in the same time, whether the address
is unknown, the password is wrong, or the account has no password at all.
"""

import logging
import secrets

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import UnauthenticatedError
from app.features.audit_logs import service as audit_logs
from app.features.auth import lockout, rate_limit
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

# What these events are called in `audit_logs`. Never reword one in use: the
# trail is read by matching on it.
SIGNED_IN = "auth.signed_in"
SIGN_IN_FAILED = "auth.sign_in_failed"


async def sign_in(
    db: AsyncSession,
    client: Redis,
    session_factory: async_sessionmaker[AsyncSession],
    ip: str,
    email: str,
    password: str,
) -> str:
    """Check the credentials and open a session; returns its token.

    Raises `UnauthenticatedError` for an unknown address, a wrong password and
    an account without one alike — same response, and the same Argon2 work
    behind it, because the time taken is an answer too. Raises
    `TooManyRequestsError` before any of that when `ip` has spent its
    allowance, so a blocked address costs no hashing.

    **A locked account is one of those alike cases.** Saying so would turn
    lockout into a way to ask whether an address has an account — lock it, and
    read the answer off the response — so it is refused in the same words as a
    wrong password.
    """
    await rate_limit.guard(client, ip)

    credentials = await hr_users.credentials_for(db, email)
    stored = credentials.password_hash if credentials else None

    # Deliberately not short-circuited: the verify runs before anything is
    # decided, so the unknown-address path cannot return early and, by being
    # quick about it, say that the address is free.
    matched = verify_password(stored or _NO_SUCH_PASSWORD, password)
    locked = credentials is not None and lockout.is_locked(credentials.locked_until)

    if credentials is None or stored is None or not matched or locked:
        await rate_limit.record_failure(client, ip)
        if credentials is not None:
            # An unknown address has no account to count against. Whether a
            # failure counts at all is `lockout`'s rule, not this one's — it
            # gets the lock and decides.
            await lockout.record_failure(
                client, session_factory, credentials.hr_user_id, credentials.locked_until, ip
            )
        await audit_logs.record(
            session_factory,
            action=SIGN_IN_FAILED,
            # None for an address that belongs to nobody. What was typed is not
            # recorded — see `audit_logs.service.record`.
            hr_user_id=credentials.hr_user_id if credentials else None,
            ip_address=ip,
        )
        raise UnauthenticatedError(_REFUSED)

    await lockout.clear(client, credentials.hr_user_id)

    token = await sessions.start(db, credentials.hr_user_id)
    await audit_logs.record(
        session_factory, action=SIGNED_IN, hr_user_id=credentials.hr_user_id, ip_address=ip
    )
    # The id, never the address: a log line is not the place for an email.
    logger.info("signed in", extra={"event": SIGNED_IN, "hrUserId": str(credentials.hr_user_id)})
    return token
