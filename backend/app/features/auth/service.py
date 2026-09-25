"""Signing in: the rules, with no idea that HTTP exists.

The whole job is to answer one question — does this email and password open a
session — and to answer it the same way, in the same time, whether the address
is unknown, the password is wrong, or the account has no password at all.
"""

import logging
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import (
    ForbiddenError,
    ServiceUnavailableError,
    TooManyRequestsError,
    UnauthenticatedError,
    UnprocessableError,
)
from app.features.audit_logs import service as audit_logs
from app.features.auth import lockout, rate_limit, sign_in_code, verification_code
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

# The one refusal that is *not* that message, and the one time saying more is
# safe: it is reached only by somebody who has already produced the right
# password, so it tells them nothing about the account they did not know.
_UNVERIFIED = "Confirm your email address to sign in. Enter the code we emailed you."
UNVERIFIED_CODE = "EMAIL_NOT_VERIFIED"

# What these events are called in `audit_logs`. Never reword one in use: the
# trail is read by matching on it.
SIGNED_IN = "auth.signed_in"
SIGNED_OUT = "auth.signed_out"
SIGN_IN_FAILED = "auth.sign_in_failed"
# The right password against an address nobody has confirmed. Its own event
# rather than `SIGN_IN_FAILED`: nothing was guessed wrong, and a rate of these
# is people not finding the email — which is a product problem, not an attack.
SIGN_IN_UNVERIFIED = "auth.sign_in_unverified"
SIGNED_UP = "auth.signed_up"
SIGNUP_DUPLICATE = "auth.signup_duplicate"
VERIFIED = "auth.verified"
VERIFICATION_RESENT = "auth.verification_resent"
PROFILE_UPDATED = "auth.profile_updated"
# An owner's password was right and their code has gone out (T41a, D22).
SIGN_IN_CODE_SENT = "auth.sign_in_code_sent"
# A code that was wrong, expired, used, or for a challenge that never existed.
SIGN_IN_CODE_FAILED = "auth.sign_in_code_failed"

_CODE_REFUSED = "That code is not right, or it has expired. Sign in again for a new one."
_CODE_NOT_SENT = "We could not send your sign-in code. Try again shortly."


@dataclass(frozen=True, slots=True)
class SessionStarted:
    """Signed in: the token goes in the cookie."""

    token: str


@dataclass(frozen=True, slots=True)
class CodeSent:
    """Not signed in yet: an owner's code has been emailed (D22), and the
    browser holds this id until the code is typed."""

    challenge_id: str


async def sign_in(
    db: AsyncSession,
    client: Redis,
    session_factory: async_sessionmaker[AsyncSession],
    ip: str,
    email: str,
    password: str,
    *,
    mailer: Mailer,
    code_required: Callable[[str], bool],
) -> SessionStarted | CodeSent:
    """Check the credentials and open a session — or, for an owner, email a
    code and open nothing until it comes back (T41a, D22).

    `code_required` is asked about the account's own address once everything
    else has passed, so it cannot be used to learn anything the password did
    not already prove.

    Raises `UnauthenticatedError` for an unknown address, a wrong password and
    an account without one alike — same response, and the same Argon2 work
    behind it, because the time taken is an answer too. Raises
    `TooManyRequestsError` before any of that when `ip` has spent its
    allowance, so a blocked address costs no hashing.

    **A locked account is one of those alike cases.** Saying so would turn
    lockout into a way to ask whether an address has an account — lock it, and
    read the answer off the response — so it is refused in the same words as a
    wrong password.

    **An unconfirmed address is not.** It raises `ForbiddenError` with
    `EMAIL_NOT_VERIFIED`, and it is checked only once the password has already
    matched — so the one refusal that says something specific is reachable only
    by somebody who could have signed in anyway (D4, T06.4c).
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

    # **After the password, never before.** Refusing an unconfirmed address is
    # the one answer here that is not `_REFUSED`, and it is only reachable by
    # somebody who already knows the password — so it cannot be used to ask
    # whether an address has an account. Checking it first would hand that
    # question to anybody.
    if not credentials.email_verified:
        await audit_logs.record_regardless(
            session_factory,
            action=SIGN_IN_UNVERIFIED,
            hr_user_id=credentials.hr_user_id,
            ip_address=ip,
        )
        logger.info(
            "sign-in refused, address not confirmed",
            extra={
                "event": SIGN_IN_UNVERIFIED,
                "hrUserId": str(credentials.hr_user_id),
            },
        )
        raise ForbiddenError(_UNVERIFIED, code=UNVERIFIED_CODE)

    profile = await hr_users.profile_for(db, credentials.hr_user_id)
    if profile is not None and code_required(profile.email):
        return await _send_code(db, client, mailer, ip, credentials.hr_user_id, profile.email)

    return SessionStarted(await _start_session(db, credentials.hr_user_id, ip))


async def _start_session(db: AsyncSession, hr_user_id: UUID, ip: str) -> str:
    token = await sessions.start(db, hr_user_id)
    # The caller's transaction: this row and the session it records commit
    # together, or neither does.
    await audit_logs.record(db, action=SIGNED_IN, hr_user_id=hr_user_id, ip_address=ip)
    # The id, never the address: a log line is not the place for an email.
    logger.info("signed in", extra={"event": SIGNED_IN, "hrUserId": str(hr_user_id)})
    return token


async def _send_code(
    db: AsyncSession, client: Redis, mailer: Mailer, ip: str, hr_user_id: UUID, email: str
) -> CodeSent:
    """Issue a challenge and email its code. A code that could not be sent is
    forgotten at once, and the owner told to try again — there is nothing to
    type, and a challenge nobody can answer is only a thing to guess at."""
    challenge_id, code = await sign_in_code.issue(client, hr_user_id)
    try:
        await mailer.send_sign_in_code(
            email=email, code=code, minutes=int(sign_in_code.LIFETIME.total_seconds() // 60)
        )
    except MailerError:
        await sign_in_code.discard(client, challenge_id)
        raise ServiceUnavailableError(_CODE_NOT_SENT) from None
    await audit_logs.record(db, action=SIGN_IN_CODE_SENT, hr_user_id=hr_user_id, ip_address=ip)
    logger.info(
        "sign-in code sent", extra={"event": SIGN_IN_CODE_SENT, "hrUserId": str(hr_user_id)}
    )
    return CodeSent(challenge_id)


async def complete_sign_in(
    db: AsyncSession,
    client: Redis,
    session_factory: async_sessionmaker[AsyncSession],
    ip: str,
    challenge_id: str,
    code: str,
) -> str:
    """Exchange an emailed code for a session; returns its token (D22).

    **A wrong code counts like a wrong password** against the address it came
    from, so the per-address limit covers both halves of an owner's sign-in —
    and each challenge takes only a handful of tries before it is gone.
    Wrong, expired, used and unknown are one refusal, in one sentence.
    """
    await rate_limit.guard(client, ip)
    redeemed = await sign_in_code.redeem(client, challenge_id, code)
    if not redeemed.accepted or redeemed.hr_user_id is None:
        await rate_limit.record_failure(client, ip)
        await audit_logs.record_regardless(
            session_factory,
            action=SIGN_IN_CODE_FAILED,
            hr_user_id=redeemed.hr_user_id,
            ip_address=ip,
        )
        raise UnauthenticatedError(_CODE_REFUSED)
    return await _start_session(db, redeemed.hr_user_id, ip)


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
    ip: str,
    name: str,
    email: str,
    password: str,
    max_attempts: int,
    company_name: str | None = None,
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
    hr_user_id = await hr_users.create(
        db, name=name, email=email, password_hash=password_hash, company_name=company_name
    )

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
        await _send_verification_code(client, mailer, hr_user_id, email)
    except MailerError as exc:
        # **The account survives a provider having a bad minute.** Letting this
        # reach the request would roll the signup back, and the person on the
        # form would be told to try again — against a provider that is still
        # down, having lost the account they just made. They can ask for a new
        # code from the same screen, which is a click; a rolled-back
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
    ip: str,
    *,
    hr_user_id: UUID | None = None,
    email: str | None = None,
) -> None:
    """Send a new confirmation code, replacing the old one.

    **Two callers, one answer.** A signed-in HR passes `hr_user_id` and the
    address comes from their session — nothing to mistype and nobody to
    enumerate. Somebody refused a sign-in for an unconfirmed address has no
    session yet, so they pass the `email` they just typed; that path answers
    the same 202 whatever the address turns out to be, because saying
    otherwise would make this a way to ask who has an account here.

    Does nothing for an account that is already verified, and says nothing
    about it either: a code is pointless there, and the answer is the same 202
    so the screen has one thing to handle. It still costs an attempt — free
    retries against a verified account is a limit worth nothing.
    """
    if hr_user_id is None:
        # The caller, not the address: counting per address would make "is this
        # one limited yet?" a way to ask whether it has an account.
        await rate_limit.guard_anonymous_resend(client, ip)
        await rate_limit.record_anonymous_resend(client, ip)
        credentials = await hr_users.credentials_for(db, email) if email else None
        if credentials is None:
            return
        hr_user_id = credentials.hr_user_id
        try:
            # The per-account limit applies underneath, so one address cannot be
            # mailed from a hundred callers. Swallowed rather than raised: a 429
            # here and a 202 there is the difference this endpoint must not show.
            await rate_limit.guard_resend(client, hr_user_id)
        except TooManyRequestsError:
            # Silent to the caller, not to us — a refusal that leaves no trace
            # anywhere is one nobody can explain when somebody writes in to say
            # the code never arrived.
            logger.info(
                "verification code not resent, the account is over its allowance",
                extra={
                    "event": "auth.resend_rate_limited",
                    "hrUserId": str(hr_user_id),
                },
            )
            return
    else:
        await rate_limit.guard_resend(client, hr_user_id)
    await rate_limit.record_resend(client, hr_user_id)

    profile = await hr_users.profile_for(db, hr_user_id)
    if profile is None or profile.email_verified:
        return

    await audit_logs.record(db, action=VERIFICATION_RESENT, hr_user_id=hr_user_id, ip_address=ip)
    try:
        await _send_verification_code(client, mailer, hr_user_id, profile.email)
    except MailerError as exc:
        # **The opposite decision to the one in `sign_up`, for the opposite
        # reason.** There is no account to lose here and nothing else this
        # request was for, so answering 202 would be telling somebody a code is
        # on its way when none is. The request rolls back with it, which takes
        # the "resent" trail entry that never happened.
        raise ServiceUnavailableError(
            "We could not send the email just now. Please try again in a moment."
        ) from exc
    logger.info(
        "verification code resent",
        extra={"event": VERIFICATION_RESENT, "hrUserId": str(hr_user_id)},
    )


# One sentence for every way a code can fail: wrong, expired, used, replaced by
# a newer one, or for an address nobody has. Telling them apart would say
# whether an account exists.
_BAD_CODE = "That code is not right, or it has expired. Ask for a new one."


async def _send_verification_code(
    client: Redis, mailer: Mailer, hr_user_id: UUID, email: str
) -> None:
    """Issue a code — replacing any the account had — and email it."""
    code = await verification_code.issue(client, hr_user_id)
    await mailer.send_verification_code(
        email=email, code=code, minutes=int(verification_code.LIFETIME.total_seconds() // 60)
    )


_SIGN_IN = "Sign in to continue."


async def update_profile(
    db: AsyncSession, hr_user_id: UUID, ip: str, changes: dict[str, Any]
) -> hr_users.Profile:
    """Change what the signed-in HR says about themselves.

    Here rather than in `hr_users` for the reason every write in this file is:
    `hr_users` owns the account and this feature owns what a *request* may do
    to it — which includes writing the trail entry, in the caller's own
    transaction, so a row saying the profile changed cannot outlive the change
    itself.

    Raises `UnauthenticatedError` when the account has gone under a live
    session, which is what `GET /auth/me` answers in the same situation:
    cascades make it unreachable, and it should read as signed out rather than
    as a crash.

    **Nothing is recorded when nothing was sent.** An empty PATCH is a no-op,
    and a line in somebody's history saying they changed their profile when
    they did not is worse than no line.
    """
    if not changes:
        profile = await hr_users.profile_for(db, hr_user_id)
        if profile is None:
            raise UnauthenticatedError(_SIGN_IN)
        return profile

    profile = await hr_users.update_profile(db, hr_user_id, changes)
    if profile is None:
        raise UnauthenticatedError(_SIGN_IN)

    await audit_logs.record(db, action=PROFILE_UPDATED, hr_user_id=hr_user_id, ip_address=ip)
    # The fields that changed, never their values: a name and a company are the
    # customer's own, and logs are not where a person's details belong.
    logger.info(
        "profile updated",
        extra={
            "event": PROFILE_UPDATED,
            "hrUserId": str(hr_user_id),
            "fields": sorted(changes),
        },
    )
    return profile


async def verify(db: AsyncSession, client: Redis, ip: str, email: str, code: str) -> None:
    """Confirm an address from the code emailed to it (D4, revised).

    **One refusal for every failure** — a wrong code, an expired one, one used
    already, and an address nobody has — in the same time, since an unknown
    address still costs the same Redis round trip. Wrong codes count against
    the caller's address like wrong passwords do, and each code takes only a
    handful before it is gone; a new one is a rate-limited resend.

    An address already confirmed has no live code, so it is refused like any
    other: saying "already verified" would say the account exists.
    """
    await rate_limit.guard(client, ip)
    credentials = await hr_users.credentials_for(db, email)
    accepted = await verification_code.redeem(
        client, credentials.hr_user_id if credentials else None, code
    )
    if credentials is None or not accepted:
        await rate_limit.record_failure(client, ip)
        raise UnprocessableError(_BAD_CODE, code="INVALID_CODE")

    await hr_users.mark_verified(db, credentials.hr_user_id)
    await audit_logs.record(db, action=VERIFIED, hr_user_id=credentials.hr_user_id, ip_address=ip)
    logger.info(
        "address verified", extra={"event": VERIFIED, "hrUserId": str(credentials.hr_user_id)}
    )
