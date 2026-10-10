"""Signing in: the rules, with no idea that HTTP exists.

The whole job is to answer one question, does this email and password open a
session, and to answer it the same way, in the same time, whether the address
is unknown, the password is wrong, or the account has no password at all.
"""

import logging
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi import BackgroundTasks
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    TooManyRequestsError,
    UnauthenticatedError,
    UnprocessableError,
)
from app.core.mailer import Mailer, MailerError
from app.features.audit_logs import service as audit_logs
from app.features.auth import (
    lockout,
    rate_limit,
    reset_code,
    sign_in_code,
    trusted_device,
    verification_code,
)
from app.features.hr_users import service as hr_users
from app.features.hr_users.passwords import hash_password, verify_password
from app.features.sessions import service as sessions

logger = logging.getLogger(__name__)

# What gets checked when there is no real hash to check against. Hashing a
# value nobody can produce means an unknown address costs exactly what a known
# one does, the comparison always fails, and it fails after the same work.
# Built at import rather than pasted in as a literal, so it cannot be a hash
# somebody once knew the input to.
_NO_SUCH_PASSWORD = hash_password(secrets.token_urlsafe(32))

# One message for a wrong password, a locked account and an account without
# one alike.
_REFUSED = "Email or password is incorrect."

# **Whether an address has an account is said plainly** (decided 2026-09-28,
# `.claude/docs/production-readiness.md`, "Signing up with an address that
# already has an account"): on signup, sign-in and "forgot password". That an
# address uses an HR tool is worth little, and checking addresses in bulk is
# what Turnstile and the per-IP limits are for.
_ACCOUNT_EXISTS = "An account with this email already exists."
ACCOUNT_EXISTS_CODE = "ACCOUNT_EXISTS"
_NO_ACCOUNT = "No account with this email."
NO_ACCOUNT_CODE = "NO_ACCOUNT"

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
# is people not finding the email, which is a product problem, not an attack.
SIGN_IN_UNVERIFIED = "auth.sign_in_unverified"
SIGNED_UP = "auth.signed_up"
SIGNUP_DUPLICATE = "auth.signup_duplicate"
# A code was asked for to confirm an address nobody has yet. A log event only:
# there is no account to record it against until the code comes back.
SIGNUP_STARTED = "auth.signup_started"
VERIFIED = "auth.verified"
VERIFICATION_RESENT = "auth.verification_resent"
PROFILE_UPDATED = "auth.profile_updated"
# Somebody asked to reset the password of an account that exists. Recorded
# against it, which is how its owner could later see that somebody tried.
PASSWORD_RESET_REQUESTED = "auth.password_reset_requested"  # noqa: S105 - an event name, not a credential
# A new password set from a reset code; every session was ended with it.
PASSWORD_RESET = "auth.password_reset"  # noqa: S105 - an event name, not a credential
# A signed-in HR changed their own password; their other sessions were ended.
PASSWORD_CHANGED = "auth.password_changed"  # noqa: S105 - an event name, not a credential
# A wrong current password on the change form (2026-10-03), recorded like a
# failed sign-in, since it is the same guess.
PASSWORD_CHANGE_FAILED = "auth.password_change_failed"  # noqa: S105 - an event name
# A right password, and a code has gone out: always for an owner (T41a, D22),
# and for anybody else on a browser they have not had remembered.
SIGN_IN_CODE_SENT = "auth.sign_in_code_sent"
# A code that was wrong, expired, used, or for a challenge that never existed.
SIGN_IN_CODE_FAILED = "auth.sign_in_code_failed"

# What each kind of code waits a minute from, in `rate_limit.cooled_down`.
VERIFICATION_CODES = "verification"
RESET_CODES = "reset"

_CODE_REFUSED = "That code is not right, or it has expired. Sign in again for a new one."
_CODE_NOT_SENT = "We could not send your sign-in code. Try again shortly."


@dataclass(frozen=True, slots=True)
class SessionStarted:
    """Signed in: the token goes in the cookie."""

    token: str


@dataclass(frozen=True, slots=True)
class CodeSent:
    """Not signed in yet: a code has been emailed, and the browser holds this
    id until it is typed. `can_remember` is false for an owner, who is asked
    every time (D22), so "Remember this device" would promise nothing."""

    challenge_id: str
    can_remember: bool


@dataclass(frozen=True, slots=True)
class CodeAccepted:
    """Signed in through the code: the session token, and the trusted-device
    token when the HR asked for this browser to be remembered."""

    token: str
    device_token: str | None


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
    device_token: str | None,
    new_device_code: bool,
) -> SessionStarted | CodeSent:
    """Check the credentials and open a session, or email a code and open
    nothing until it comes back: for an owner every time (T41a, D22), and,
    with `new_device_code`, for anybody on a browser whose `device_token` was
    not remembered for this account (2026-10-05).

    `code_required` is asked about the account's own address once everything
    else has passed, and the device only then too, so neither can be used to
    learn anything the password did not already prove.

    Raises `UnauthenticatedError` with `NO_ACCOUNT` for an address nobody has
    (said plainly, decided 2026-09-28), and in one wording for a wrong
    password and an account without one alike. Raises
    `TooManyRequestsError` before any of that when `ip` has spent its
    allowance, so a blocked address costs no hashing.

    **A locked account is one of those alike cases.** Saying so would turn
    lockout into a way to ask whether an address has an account, lock it, and
    read the answer off the response, so it is refused in the same words as a
    wrong password. The lock is on this account *from `ip`* (`lockout`), so
    somebody guessing from elsewhere never keeps the HR out.

    **An unconfirmed address is not.** It raises `ForbiddenError` with
    `EMAIL_NOT_VERIFIED`, and it is checked only once the password has already
    matched, so the one refusal that says something specific is reachable only
    by somebody who could have signed in anyway (D4, T06.4c).
    """
    async with rate_limit.guess(client, ip) as guess:
        credentials = await hr_users.credentials_for(db, email)
        stored = credentials.password_hash if credentials else None

        # Not short-circuited: the verify and the lock are both checked before
        # anything is decided, and every failure below, an unknown address
        # included, counts as a guess against `ip`, which is what keeps trying
        # addresses in bulk slow.
        matched = verify_password(stored or _NO_SUCH_PASSWORD, password)
        locked = await lockout.is_locked(
            client, credentials.hr_user_id if credentials else None, ip
        )

        if credentials is None or stored is None or not matched or locked:
            guess.wrong()
            if credentials is not None:
                # An unknown address has no account to count against. Whether
                # a failure counts at all is `lockout`'s rule, not this one's,
                # it knows about the lock and decides.
                await lockout.record_failure(client, session_factory, credentials.hr_user_id, ip)
            await audit_logs.record_regardless(
                session_factory,
                action=SIGN_IN_FAILED,
                # None for an address that belongs to nobody. What was typed is
                # not recorded, see `audit_logs.service.record`.
                hr_user_id=credentials.hr_user_id if credentials else None,
                ip_address=ip,
            )
            if credentials is None:
                raise UnauthenticatedError(_NO_ACCOUNT, code=NO_ACCOUNT_CODE)
            raise UnauthenticatedError(_REFUSED)

    await lockout.clear(client, credentials.hr_user_id, ip)

    # **After the password, never before.** Refusing an unconfirmed address is
    # the one answer here that is not `_REFUSED`, and it is only reachable by
    # somebody who already knows the password, so it cannot be used to ask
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
    if profile is not None:
        if code_required(profile.email):
            return await _send_code(
                db, client, mailer, ip, credentials.hr_user_id, profile.email, can_remember=False
            )
        if new_device_code and not await trusted_device.is_trusted(
            client, device_token, credentials.hr_user_id
        ):
            return await _send_code(
                db, client, mailer, ip, credentials.hr_user_id, profile.email, can_remember=True
            )

    return SessionStarted(await _start_session(db, credentials.hr_user_id, ip))


async def _start_session(
    db: AsyncSession, hr_user_id: UUID, ip: str, *, second_factor: bool = False
) -> str:
    token = await sessions.start(db, hr_user_id, second_factor=second_factor)
    # The caller's transaction: this row and the session it records commit
    # together, or neither does.
    await audit_logs.record(db, action=SIGNED_IN, hr_user_id=hr_user_id, ip_address=ip)
    # The id, never the address: a log line is not the place for an email.
    logger.info("signed in", extra={"event": SIGNED_IN, "hrUserId": str(hr_user_id)})
    return token


async def _send_code(
    db: AsyncSession,
    client: Redis,
    mailer: Mailer,
    ip: str,
    hr_user_id: UUID,
    email: str,
    *,
    can_remember: bool,
) -> CodeSent:
    """Issue a challenge and email its code. A code that could not be sent is
    forgotten at once, and the HR told to try again, there is nothing to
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
    return CodeSent(challenge_id, can_remember)


async def complete_sign_in(
    db: AsyncSession,
    client: Redis,
    session_factory: async_sessionmaker[AsyncSession],
    ip: str,
    challenge_id: str,
    code: str,
    *,
    remember: bool,
) -> CodeAccepted:
    """Exchange an emailed code for a session (D22), and with `remember`, trust
    this browser for the account from now on (`trusted_device`).

    **A wrong code counts like a wrong password** against the address it came
    from, so the per-address limit covers both halves of an owner's sign-in,
    and each challenge takes only a handful of tries before it is gone.
    Wrong, expired, used and unknown are one refusal, in one sentence.
    """
    async with rate_limit.guess(client, ip) as guess:
        redeemed = await sign_in_code.redeem(client, challenge_id, code)
        if not redeemed.accepted or redeemed.hr_user_id is None:
            guess.wrong()
            await audit_logs.record_regardless(
                session_factory,
                action=SIGN_IN_CODE_FAILED,
                hr_user_id=redeemed.hr_user_id,
                ip_address=ip,
            )
            raise UnauthenticatedError(_CODE_REFUSED)
    # **Marked on the session**, so `/admin` can insist on a session that came
    # through this step rather than trust that every owner's session did.
    token = await _start_session(db, redeemed.hr_user_id, ip, second_factor=True)
    device_token = await trusted_device.remember(client, redeemed.hr_user_id) if remember else None
    return CodeAccepted(token, device_token)


async def sign_out(db: AsyncSession, ip: str, token: str | None, hr_user_id: UUID | None) -> None:
    """End the session on the server, and say so in the trail (T20a.1).

    **A trail with sign-ins and no sign-outs cannot answer the question it is
    kept for**: whether a session was still open at the time something
    happened. It is the cheapest entry in the table and the one that closes the
    pair.

    Recorded only when a live session was actually ended. A cookie that expired
    an hour ago, or a second click of sign out, revokes nothing and belongs to
    nobody, a row for it would name no actor and describe no change. The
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


async def _deliver(send: Callable[[], Awaitable[None]], event: str) -> None:
    """Send one email after the response has gone.

    **After, never during**: how long a request takes must not depend on
    whether an address has an account, and an email to a provider is the
    slowest thing any of these requests would otherwise do on only one of its
    paths. The price is that a failed send cannot be reported to the person
    waiting for it; it is logged here, counted by the mailer
    (`emails_total`), and paged on (`ops/alerts.yaml`), and "Send a new code"
    is on their screen.
    """
    try:
        await send()
    except MailerError as exc:
        logger.warning("an email did not go out", extra={"event": event, "err": str(exc)})


async def sign_up(
    db: AsyncSession,
    client: Redis,
    session_factory: async_sessionmaker[AsyncSession],
    mailer: Mailer,
    later: BackgroundTasks,
    ip: str,
    email: str,
    max_attempts: int,
    daily_email_cap: int,
) -> None:
    """Start a signup: email this address a code, or, if it already has an
    account, refuse with `ACCOUNT_EXISTS` and send nothing.

    **No account is made here** (D4, revised 2026-09-27). The account is
    created when the code comes back, with the password sent alongside it
    (`verify`), so only somebody who reads the address can ever set its
    password. Making it here, with whatever password the form held, let
    anybody claim an address they did not own and then have its real owner
    confirm it for them.

    **A taken address is said plainly** (decided 2026-09-28), so the person
    can sign in instead of waiting for a code that is not coming.
    """
    # Counted before the outcome is known: counting only the ones that led
    # somewhere would let a script probe addresses for free.
    await rate_limit.guard_signup(client, ip, max_attempts)
    await rate_limit.guard_daily_emails(client, daily_email_cap)

    credentials = await hr_users.credentials_for(db, email)
    if credentials is not None and credentials.email_verified:
        # Recorded against the account it names, in a transaction of its own
        # since this request is refused, which is how its owner could later be
        # told somebody tried.
        await audit_logs.record_regardless(
            session_factory,
            action=SIGNUP_DUPLICATE,
            hr_user_id=credentials.hr_user_id,
            ip_address=ip,
        )
        raise ConflictError(_ACCOUNT_EXISTS, code=ACCOUNT_EXISTS_CODE)

    await verification_code.mark_pending(client, email)
    if not await rate_limit.cooled_down(client, VERIFICATION_CODES, email):
        logger.info(
            "signup code not sent, one went to the address under a minute ago",
            extra={"event": "auth.code_cooldown"},
        )
        return
    if not await rate_limit.may_email(client, email):
        logger.info(
            "signup code not sent, the address is over its allowance",
            extra={"event": "auth.address_email_limited"},
        )
        return
    if not await _fits_today(client, daily_email_cap):
        return
    code = await verification_code.issue(client, email)
    later.add_task(_deliver, _code_sender(mailer, email, code), "auth.verification_email_failed")
    logger.info("signup started", extra={"event": SIGNUP_STARTED})


async def _fits_today(client: Redis, daily_email_cap: int) -> bool:
    """Count this email against the site's day; False drops it, logged."""
    if await rate_limit.may_email_today(client, daily_email_cap):
        return True
    logger.warning(
        "auth email not sent, the day's allowance ran out",
        extra={"event": "auth.daily_emails_used", "cap": daily_email_cap},
    )
    return False


def _code_sender(mailer: Mailer, email: str, code: str) -> Callable[[], Awaitable[None]]:
    minutes = int(verification_code.LIFETIME.total_seconds() // 60)
    return lambda: mailer.send_verification_code(email=email, code=code, minutes=minutes)


async def resend_verification(
    db: AsyncSession,
    client: Redis,
    mailer: Mailer,
    later: BackgroundTasks,
    ip: str,
    *,
    daily_email_cap: int,
    hr_user_id: UUID | None = None,
    email: str | None = None,
) -> None:
    """Send a new confirmation code, replacing the old one.

    For a signup waiting on its code, and for an account made before
    2026-09-27 whose address was never confirmed. **One answer, 202, for
    every address**: one with a signup waiting, one with a confirmed account,
    and one nobody has used, because telling them apart would say who has an
    account here. The per-address email limit applies to all three alike.

    A signed-in HR passes `hr_user_id` instead, and the address comes from
    their session. Nobody signed in is unconfirmed any more, so for them this
    is a no-op kept for the contract.
    """
    if hr_user_id is not None:
        profile = await hr_users.profile_for(db, hr_user_id)
        if profile is None or profile.email_verified:
            return
        email = profile.email
    else:
        # The caller, not the address: counting per address would make "is this
        # one limited yet?" a way to ask whether it has an account.
        await rate_limit.guard_anonymous_resend(client, ip)
        if not email:
            return
    await rate_limit.guard_daily_emails(client, daily_email_cap)

    credentials = await hr_users.credentials_for(db, email)
    pending = await verification_code.is_pending(client, email)
    waiting = pending if credentials is None else not credentials.email_verified
    if not waiting:
        return
    if not await rate_limit.cooled_down(client, VERIFICATION_CODES, email):
        logger.info(
            "verification code not resent, one went to the address under a minute ago",
            extra={"event": "auth.code_cooldown"},
        )
        return
    if not await rate_limit.may_email(client, email):
        # Silent to the caller, not to us: a refusal that leaves no trace is
        # one nobody can explain when somebody writes in about a missing code.
        logger.info(
            "verification code not resent, the address is over its allowance",
            extra={"event": "auth.address_email_limited"},
        )
        return
    if not await _fits_today(client, daily_email_cap):
        return

    code = await verification_code.issue(client, email)
    await audit_logs.record(
        db,
        action=VERIFICATION_RESENT,
        hr_user_id=credentials.hr_user_id if credentials else None,
        ip_address=ip,
    )
    later.add_task(_deliver, _code_sender(mailer, email, code), "auth.verification_email_failed")
    logger.info("verification code resent", extra={"event": VERIFICATION_RESENT})


# One sentence for every way a code can fail: wrong, expired, used, replaced by
# a newer one, or for an address nobody has. Telling them apart would say
# whether an account exists.
_BAD_CODE = "That code is not right, or it has expired. Ask for a new one."
_NAME_NEEDED = "Tell us your name to finish signing up."
_COUNTRY_NEEDED = "Tell us your country to finish signing up."


_SIGN_IN = "Sign in to continue."


async def update_profile(
    db: AsyncSession, hr_user_id: UUID, ip: str, changes: dict[str, Any]
) -> hr_users.Profile:
    """Change what the signed-in HR says about themselves.

    Here rather than in `hr_users` for the reason every write in this file is:
    `hr_users` owns the account and this feature owns what a *request* may do
    to it, which includes writing the trail entry, in the caller's own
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


async def verify(
    db: AsyncSession,
    client: Redis,
    ip: str,
    email: str,
    code: str,
    *,
    mailer: Mailer,
    later: BackgroundTasks,
    settings: Settings,
    password: str,
    name: str | None = None,
    company_name: str | None = None,
    country: str | None = None,
) -> None:
    """Confirm an address from the code emailed to it, and **make the account
    with the password sent alongside the code** (D4, revised 2026-09-27).
    A welcome email follows, once, after the commit.

    The code proves who reads the address, so the password that arrives with
    it is the one the account gets. For an address that has never had an
    account, this creates it; for one made before this change and never
    confirmed, it replaces whatever password that account was made with,
    because nobody had proven the address was theirs.

    **One refusal for every failure**: a wrong code, an expired one, one used
    already, and an address nobody has. Wrong codes count against the caller's
    address like wrong passwords, and each code takes only a handful before it
    is gone; a new one is a rate-limited resend.
    """
    async with rate_limit.guess(client, ip) as guess:
        credentials = await hr_users.credentials_for(db, email)
        accepted = await verification_code.redeem(client, email, code)
        if not accepted or (credentials is not None and credentials.email_verified):
            guess.wrong()
            raise UnprocessableError(_BAD_CODE, code="INVALID_CODE")

    password_hash = hash_password(password)
    if credentials is None:
        if not name:
            # Reachable only by a client that left the name out with the right
            # code, which the signup page never does.
            raise UnprocessableError(_NAME_NEEDED, code="NAME_REQUIRED")
        if not country:
            # The same: the signup page always sends one (2026-10-11).
            raise UnprocessableError(_COUNTRY_NEEDED, code="COUNTRY_REQUIRED")
        created = await hr_users.create(
            db,
            name=name,
            email=email,
            password_hash=password_hash,
            company_name=company_name,
            country=country,
        )
        if created is None:
            # Two confirmations of one address at the same moment: the other won.
            raise UnprocessableError(_BAD_CODE, code="INVALID_CODE")
        hr_user_id = created
        await audit_logs.record(db, action=SIGNED_UP, hr_user_id=hr_user_id, ip_address=ip)
    else:
        hr_user_id = credentials.hr_user_id
        await hr_users.set_password(db, hr_user_id, password_hash)
        changes = {
            key: value
            for key, value in (("name", name), ("company_name", company_name))
            if value is not None
        }
        if changes:
            await hr_users.update_profile(db, hr_user_id, changes)
        await lockout.clear(client, hr_user_id, ip)

    await hr_users.mark_verified(db, hr_user_id)
    await verification_code.clear_pending(client, email)
    await audit_logs.record(db, action=VERIFIED, hr_user_id=hr_user_id, ip_address=ip)
    logger.info("address verified", extra={"event": VERIFIED, "hrUserId": str(hr_user_id)})

    # **Once**: a confirmed address cannot be confirmed again (the refusal
    # above), so this is the only time it goes. After the commit, like every
    # signup email (`_deliver`): a provider having a bad minute must not undo
    # an account that was just made.
    profile = await hr_users.profile_for(db, hr_user_id)
    welcome_name = profile.name if profile else (name or "there")
    # The overview, which is where a signed-in HR lands.
    link = settings.public_base_url.rstrip("/") + "/overview"
    later.add_task(
        _deliver,
        lambda: mailer.send_welcome(
            email=email,
            name=welcome_name,
            link=link,
            cvs=settings.free_cv_allowance,
            openings=settings.free_job_allowance,
            phone_screens=settings.free_interview_allowance,
        ),
        "auth.welcome_email_failed",
    )


_CHANGE_LOCKED = "Too many wrong passwords. Try again in 15 minutes."
_SAME_PASSWORD = "Choose a password different from your current one."  # noqa: S105
_WRONG_PASSWORD = "That is not your current password."  # noqa: S105 - a message, not a credential


async def request_password_reset(
    db: AsyncSession,
    client: Redis,
    mailer: Mailer,
    later: BackgroundTasks,
    ip: str,
    email: str,
    daily_email_cap: int,
) -> None:
    """Email a reset code to this address, or refuse with `NO_ACCOUNT` when
    nobody has it (said plainly, decided 2026-09-28). An account that was never
    confirmed is sent one too: the code proves the address, which is what
    confirming it would have done.
    """
    await rate_limit.guard_reset_request(client, ip)
    await rate_limit.guard_daily_emails(client, daily_email_cap)
    credentials = await hr_users.credentials_for(db, email)
    if credentials is None:
        raise NotFoundError(_NO_ACCOUNT, code=NO_ACCOUNT_CODE)
    if not await rate_limit.cooled_down(client, RESET_CODES, email):
        logger.info(
            "password reset code not sent, one went to the address under a minute ago",
            extra={"event": "auth.code_cooldown", "hrUserId": str(credentials.hr_user_id)},
        )
        return
    if not await rate_limit.may_email(client, email):
        logger.info(
            "password reset code not sent, the address is over its allowance",
            extra={"event": "auth.address_email_limited", "hrUserId": str(credentials.hr_user_id)},
        )
        return
    if not await _fits_today(client, daily_email_cap):
        return

    code = await reset_code.issue(client, email)
    await audit_logs.record(
        db, action=PASSWORD_RESET_REQUESTED, hr_user_id=credentials.hr_user_id, ip_address=ip
    )
    minutes = int(reset_code.LIFETIME.total_seconds() // 60)
    later.add_task(
        _deliver,
        lambda: mailer.send_password_reset_code(email=email, code=code, minutes=minutes),
        "auth.password_reset_email_failed",
    )
    logger.info(
        "password reset code sent",
        extra={"event": PASSWORD_RESET_REQUESTED, "hrUserId": str(credentials.hr_user_id)},
    )


async def reset_password(
    db: AsyncSession,
    client: Redis,
    mailer: Mailer,
    later: BackgroundTasks,
    settings: Settings,
    ip: str,
    email: str,
    code: str,
    password: str,
) -> None:
    """Set a new password from the emailed reset code, and **end every session
    of the account**, wherever it is open: whoever knew the old password may
    have one.

    Also lifts a lockout of the account from the caller's address, and
    confirms the address, since the code proved both who reads it and that
    they are not the one guessing. **One refusal for
    every failure**, counted against the caller like a wrong password.
    """
    async with rate_limit.guess(client, ip) as guess:
        credentials = await hr_users.credentials_for(db, email)
        accepted = await reset_code.redeem(client, email, code)
        if credentials is None or not accepted:
            guess.wrong()
            raise UnprocessableError(_BAD_CODE, code="INVALID_CODE")

    hr_user_id = credentials.hr_user_id
    await hr_users.set_password(db, hr_user_id, hash_password(password))
    await hr_users.mark_verified(db, hr_user_id)
    await lockout.clear(client, hr_user_id, ip)
    await sessions.revoke_all(db, hr_user_id)
    await trusted_device.forget_all(client, hr_user_id)
    await audit_logs.record(db, action=PASSWORD_RESET, hr_user_id=hr_user_id, ip_address=ip)
    logger.info("password reset", extra={"event": PASSWORD_RESET, "hrUserId": str(hr_user_id)})
    await _tell_password_changed(db, mailer, later, settings, hr_user_id, reset=True)


async def change_password(
    db: AsyncSession,
    client: Redis,
    session_factory: async_sessionmaker[AsyncSession],
    mailer: Mailer,
    later: BackgroundTasks,
    settings: Settings,
    ip: str,
    hr_user_id: UUID,
    token: str | None,
    current_password: str,
    new_password: str,
) -> None:
    """Change a signed-in HR's password, after checking the current one.

    The current password is asked for so that a session left open on somebody
    else's screen is not enough to take the account. A wrong one counts as a
    guess **against the caller's address and against this account from it**
    (2026-10-03): five lock that address out of changing it for fifteen
    minutes, as at sign-in, so a stolen session cannot work through a list.
    Each wrong one is in the trail.

    **Every other session is ended**; this one stays, so the person is not
    signed out of the page they are on. The HR is emailed that it changed, so
    a change they did not make does not go unnoticed.
    """
    async with rate_limit.guess(client, ip) as guess:
        if await lockout.is_locked(client, hr_user_id, ip):
            raise TooManyRequestsError(
                _CHANGE_LOCKED, retry_after=int(lockout.LOCKED_FOR.total_seconds())
            )
        profile = await hr_users.profile_for(db, hr_user_id)
        if profile is None:
            raise UnauthenticatedError(_SIGN_IN)
        credentials = await hr_users.credentials_for(db, profile.email)
        stored = credentials.password_hash if credentials else None
        if not verify_password(stored or _NO_SUCH_PASSWORD, current_password):
            guess.wrong()
            await lockout.record_failure(client, session_factory, hr_user_id, ip)
            await audit_logs.record_regardless(
                session_factory, action=PASSWORD_CHANGE_FAILED, hr_user_id=hr_user_id, ip_address=ip
            )
            raise UnprocessableError(
                _WRONG_PASSWORD,
                errors=[{"field": "currentPassword", "message": _WRONG_PASSWORD}],
            )

    if verify_password(stored or _NO_SUCH_PASSWORD, new_password):
        raise UnprocessableError(
            _SAME_PASSWORD, errors=[{"field": "newPassword", "message": _SAME_PASSWORD}]
        )

    await lockout.clear(client, hr_user_id, ip)
    await hr_users.set_password(db, hr_user_id, hash_password(new_password))
    await sessions.revoke_all(db, hr_user_id, except_token=token)
    await trusted_device.forget_all(client, hr_user_id)
    await audit_logs.record(db, action=PASSWORD_CHANGED, hr_user_id=hr_user_id, ip_address=ip)
    logger.info("password changed", extra={"event": PASSWORD_CHANGED, "hrUserId": str(hr_user_id)})
    await _tell_password_changed(db, mailer, later, settings, hr_user_id, reset=False)


async def _tell_password_changed(
    db: AsyncSession,
    mailer: Mailer,
    later: BackgroundTasks,
    settings: Settings,
    hr_user_id: UUID,
    *,
    reset: bool,
) -> None:
    """Email the HR that their password changed, after the response, with the
    way to take the account back if it was not them."""
    profile = await hr_users.profile_for(db, hr_user_id)
    if profile is None:
        return
    link = settings.public_base_url.rstrip("/") + "/forgot-password"
    later.add_task(
        _deliver,
        lambda: mailer.send_password_changed(
            email=profile.email, name=profile.name, link=link, reset=reset
        ),
        "auth.password_changed_email_failed",
    )
