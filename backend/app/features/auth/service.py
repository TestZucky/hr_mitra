"""Signing in: the rules, with no idea that HTTP exists.

The whole job is to answer one question — does this email and password open a
session — and to answer it the same way, in the same time, whether the address
is unknown, the password is wrong, or the account has no password at all.
"""

import logging
import secrets
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import ServiceUnavailableError, UnauthenticatedError, UnprocessableError
from app.features.audit_logs import service as audit_logs
from app.features.auth import lockout, rate_limit, tokens
from app.features.auth.mailer import Mailer, MailerError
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
SIGNED_OUT = "auth.signed_out"
SIGN_IN_FAILED = "auth.sign_in_failed"
SIGNED_UP = "auth.signed_up"
SIGNUP_DUPLICATE = "auth.signup_duplicate"
VERIFIED = "auth.verified"
VERIFICATION_RESENT = "auth.verification_resent"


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
        await audit_logs.record_regardless(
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
    # The caller's transaction: this row and the session it records commit
    # together, or neither does.
    await audit_logs.record(db, action=SIGNED_IN, hr_user_id=credentials.hr_user_id, ip_address=ip)
    # The id, never the address: a log line is not the place for an email.
    logger.info("signed in", extra={"event": SIGNED_IN, "hrUserId": str(credentials.hr_user_id)})
    return token


async def sign_out(db: AsyncSession, ip: str, token: str | None, hr_user_id: UUID | None) -> None:
    """End the session on the server, and say so in the trail (T20a.1).

    **A trail with sign-ins and no sign-outs cannot answer the question it is
    kept for**: whether a session was still open at the time something
    happened. It is the cheapest entry in the table and the one that closes the
    pair.

    Recorded only when a live session was actually ended. A cookie that expired
    an hour ago, or a second click of sign out, revokes nothing and belongs to
    nobody — a row for it would name no actor and describe no change. The
    endpoint still answers the same either way, because saying which it was is
    a way to ask the API whether a token is real.
    """
    if token is None:
        return
    await sessions.revoke(db, token)
    if hr_user_id is None:
        return

    await audit_logs.record(db, action=SIGNED_OUT, hr_user_id=hr_user_id, ip_address=ip)
    logger.info("signed out", extra={"event": SIGNED_OUT, "hrUserId": str(hr_user_id)})


async def sign_up(
    db: AsyncSession,
    client: Redis,
    mailer: Mailer,
    verification: tokens.Verification,
    ip: str,
    name: str,
    email: str,
    password: str,
    max_attempts: int,
) -> None:
    """Register an HR — or do nothing, if the address is already taken.

    **The caller is not told which.** A signup form that says "that address is
    already registered" is a way to ask whether someone has an account here,
    and for a hiring product that leaks who is hiring. So both paths answer the
    same, and both cost the same: the password is hashed before the address is
    even looked at, so the work is done whatever the answer turns out to be.

    The address that is already taken still leaves a trail — recorded against
    the account that owns it, which is how its real owner can later be told
    that somebody tried.
    """
    await rate_limit.guard_signup(client, ip, max_attempts)
    # Counted before the outcome is known: counting only the ones that created
    # an account would let a script probe addresses for free.
    await rate_limit.record_signup(client, ip)

    # Before the lookup, so a taken address costs exactly what a free one does.
    password_hash = hash_password(password)
    hr_user_id = await hr_users.create(db, name=name, email=email, password_hash=password_hash)

    if hr_user_id is None:
        taken = await hr_users.credentials_for(db, email)
        await audit_logs.record(
            db,
            action=SIGNUP_DUPLICATE,
            hr_user_id=taken.hr_user_id if taken else None,
            ip_address=ip,
        )
        return

    # Must be the caller's transaction: the account it points at has not been
    # committed yet, so a row written anywhere else has nothing to refer to.
    await audit_logs.record(db, action=SIGNED_UP, hr_user_id=hr_user_id, ip_address=ip)
    try:
        await mailer.send_verification_link(email=email, link=verification.link_for(hr_user_id))
    except MailerError as exc:
        # **The account survives a provider having a bad minute.** Letting this
        # reach the request would roll the signup back, and the person on the
        # form would be told to try again — against a provider that is still
        # down, having lost the account they just made. They can sign in
        # unverified and ask for the link again, which is a click; a rolled-back
        # signup is a stranger deciding the product does not work.
        # Its own event, not `SIGNED_UP`: they did sign up, and something
        # counting signups must not lose one because the email failed. The
        # mailer's line says what the provider answered; this one says which
        # account it cost, and the trace id ties the two together.
        logger.warning(
            "signed up, but the verification email did not go out",
            extra={
                "event": "auth.verification_email_failed",
                "hrUserId": str(hr_user_id),
                "err": str(exc),
            },
        )
    logger.info("signed up", extra={"event": SIGNED_UP, "hrUserId": str(hr_user_id)})


async def resend_verification(
    db: AsyncSession,
    client: Redis,
    mailer: Mailer,
    verification: tokens.Verification,
    ip: str,
    hr_user_id: UUID,
) -> None:
    """Send the verification link again, to the address on the caller's account.

    **Takes no address.** The caller is signed in — an unverified HR can sign in,
    they simply cannot spend anything — so the address comes from the session and
    there is no address to mistype and nobody to enumerate. That also means this
    can say nothing a signed-in person does not already know.

    Does nothing for an account that is already verified, and says nothing about
    it either: a link is pointless there, and the answer is the same 202 so the
    screen has one thing to handle. It still costs an attempt — free retries
    against a verified account is a limit worth nothing.
    """
    await rate_limit.guard_resend(client, hr_user_id)
    await rate_limit.record_resend(client, hr_user_id)

    profile = await hr_users.profile_for(db, hr_user_id)
    if profile is None or profile.email_verified:
        return

    await audit_logs.record(db, action=VERIFICATION_RESENT, hr_user_id=hr_user_id, ip_address=ip)
    try:
        await mailer.send_verification_link(
            email=profile.email, link=verification.link_for(hr_user_id)
        )
    except MailerError as exc:
        # **The opposite decision to the one in `sign_up`, for the opposite
        # reason.** There is no account to lose here and nothing else this
        # request was for, so answering 202 would be telling somebody a link is
        # on its way when none is. The request rolls back with it, which takes
        # the "resent" trail entry that never happened.
        raise ServiceUnavailableError(
            "We could not send the email just now. Please try again in a moment."
        ) from exc
    logger.info(
        "verification link resent",
        extra={"event": VERIFICATION_RESENT, "hrUserId": str(hr_user_id)},
    )


async def verify(db: AsyncSession, verification: tokens.Verification, token: str) -> None:
    """Confirm an address from the token in its link.

    Unknown, tampered with and expired are one refusal: the holder of a bad
    token has nothing to do with the difference. Verifying twice is not a
    failure — a link clicked again, or prefetched by a mail client, must not
    look like an error to the person who clicked it.
    """
    hr_user_id = tokens.verify(token, verification.secret)
    if hr_user_id is None:
        raise UnprocessableError(
            "This verification link is invalid or has expired.", code="INVALID_TOKEN"
        )

    await hr_users.mark_verified(db, hr_user_id)
    await audit_logs.record(db, action=VERIFIED, hr_user_id=hr_user_id, ip_address=None)
    logger.info("address verified", extra={"event": VERIFIED, "hrUserId": str(hr_user_id)})
