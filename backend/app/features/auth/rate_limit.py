"""How often one address may get a login wrong before it has to wait.

Argon2 makes a single guess cost about 35 ms of CPU, which is a throttle of
sorts and also the problem: without a limit, a login form is a way to spend the
server's processor as fast as requests can be sent. **Failures only**, so
working normally never costs an office its allowance. The policy and its
reasoning are in backend/README.md under Rate limiting.

**The counting moved to `app/core/rate_limit.py` in T29.2**, when uploads and
screening retries needed the same mechanism. What stayed here is what is
specific to signing in: which keys, how many, and the wording of a refusal that
must not say whether an address exists. Each is counted on one dimension:
the caller's network address for guesses and signups, and the email address
for how many messages it is sent.
"""

import hashlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import ServiceUnavailableError, TooManyRequestsError
from app.core.rate_limit import give_back, take

logger = logging.getLogger(__name__)

# Ten wrong passwords from one address in five minutes is already nobody
# typing. Generous for a person who has forgotten which password they used,
# useless to anyone working through a list.
MAX_FAILURES = 10
WINDOW = timedelta(minutes=5)

# Signing up is limited by **attempts**, not failures: every one of them costs
# an Argon2 hash whether the address was free or not, and a script working
# through a list of addresses succeeds every time, there is no failure to
# count.
#
# How many is configuration (`SIGNUP_MAX_ATTEMPTS`), unlike the login limit:
# inside compose every request from the host arrives from the Docker bridge, so
# in dev one developer testing the form spends the allowance for the machine.
# The window is not configurable, an hour is an hour either way.
SIGNUP_WINDOW = timedelta(hours=1)

# How many codes and notices one **address** may be sent in an hour, whoever
# asks: signing up, "Send a new code", and the "you already have an account"
# note all count. Per address rather than per account, because there is no
# account until a signup is confirmed, and it applies to every address alike,
# so reaching it says nothing about whether one has an account. Past it the
# caller still gets 202 and nothing is sent. Five is more than anyone needs to
# find an email that is already in their inbox.
MAX_EMAILS_PER_ADDRESS = 5
EMAILS_WINDOW = timedelta(hours=1)
# Asking for the link **without** being signed in, the state somebody is left
# in when sign-in is refused for an unconfirmed address (T06.4c). There is no
# account to count against until the address is looked up, and the answer is
# the same 202 whether or not one is found, so the caller is what is counted.
# Higher than `MAX_EMAILS_PER_ADDRESS` because one network can legitimately be
# many people in an office; the per-address limit still applies underneath.
MAX_ANONYMOUS_RESENDS = 10

# How long one address waits between two codes of one kind. Without it the
# hourly five could all go in a few seconds of "Send a new code", by a script
# or by somebody else typing the address, and leave its owner nothing to ask
# for until the hour was out. Per kind, so asking for a reset code straight
# after a signup code is not held back. Past it the caller still gets 202 and
# nothing is sent; the code already on its way still works.
CODE_COOLDOWN = timedelta(seconds=60)

_REFUSED = "Too many attempts. Try again shortly."

# The site's day of auth emails is used up (`auth_email_daily_cap`). Global,
# so saying so tells nobody anything about an address.
EMAILS_PAUSED = "AUTH_EMAILS_PAUSED"
_PAUSED = (
    "We've sent all the sign-up and reset emails we can for today. Please try again in a few hours."
)
# Kept past midnight so a day's count is never read back as missing mid-day.
_DAY_KEY_LIFETIME = timedelta(days=2)

# What the caller is told when the counters cannot be read. Deliberately the
# same shape of answer as any other outage, and deliberately not a login.
_CANNOT_CHECK = "Sign-in is briefly unavailable. Try again shortly."


def _login_key(ip: str) -> str:
    return f"login:failures:{ip}"


def _signup_key(ip: str) -> str:
    return f"signup:attempts:{ip}"


def _hashed(email: str) -> str:
    # Hashed: a rate-limit key is not where an address should be readable.
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


def _address_key(email: str) -> str:
    return f"auth:emails:{_hashed(email)}"


def _cooldown_key(kind: str, email: str) -> str:
    return f"auth:code-cooldown:{kind}:{_hashed(email)}"


def _reset_request_key(ip: str) -> str:
    return f"auth:reset-requests:ip:{ip}"


def _anonymous_resend_key(ip: str) -> str:
    return f"verification:resends:ip:{ip}"


def _day_key(now: datetime) -> str:
    return f"auth:emails:day:{now.date().isoformat()}"


def _seconds_to_midnight(now: datetime) -> int:
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(int((midnight - now).total_seconds()), 1)


async def guard_daily_emails(client: Redis, cap: int) -> None:
    """Refuse the request when today's auth emails are used up, **before**
    any address is looked up, so every caller gets the same answer and it
    says nothing about an account. Reads only; `may_email_today` counts."""
    now = datetime.now(UTC)
    try:
        sent = int(await client.get(_day_key(now)) or 0)
    except RedisError:
        logger.warning("daily email count unavailable", extra={"event": "rate_limit.unavailable"})
        raise ServiceUnavailableError(_CANNOT_CHECK) from None
    if sent >= cap:
        logger.warning(
            "auth emails paused for the rest of the day",
            extra={"event": "auth.daily_emails_used", "cap": cap},
        )
        raise TooManyRequestsError(
            _PAUSED, retry_after=_seconds_to_midnight(now), code=EMAILS_PAUSED
        )


async def may_email_today(client: Redis, cap: int) -> bool:
    """Count one auth email against the site's day, just before it is sent,
    and whether it fits. One `INCR`, so two sends at once cannot both take the
    last place. **Answers rather than raises**: one that loses that race is
    dropped silently, like a per-address refusal, and the next request meets
    `guard_daily_emails`. Fails closed, like every other count here."""
    key = _day_key(datetime.now(UTC))
    try:
        sent = await client.incr(key)
        if sent == 1:
            await client.expire(key, int(_DAY_KEY_LIFETIME.total_seconds()))
    except RedisError:
        logger.warning("daily email count unavailable", extra={"event": "rate_limit.unavailable"})
        raise ServiceUnavailableError(_CANNOT_CHECK) from None
    return int(sent) <= cap


async def _take(client: Redis, key: str, quota: int, window: timedelta, event: str) -> None:
    await take(client, key, quota, window, event, refused=_REFUSED, unavailable=_CANNOT_CHECK)


class Guess:
    """One password or code being checked, and whether it turned out wrong."""

    def __init__(self) -> None:
        self.was_wrong = False

    def wrong(self) -> None:
        """Keep this guess counted against the address it came from."""
        self.was_wrong = True


@asynccontextmanager
async def guess(client: Redis, ip: str) -> AsyncIterator[Guess]:
    """Count one guess from `ip`, or refuse it, before a password is checked,
    so a blocked address costs no Argon2. **Only a guess marked `wrong()`
    stays counted**; any other way out of the block hands its place back.

    **Counted before, not after.** Checking the count and adding to it once
    the password had failed let a burst of wrong passwords sent together all
    find the address under its limit and all be checked. Claiming the place
    first means no more than `MAX_FAILURES` guesses from one address are ever
    being checked in a window, however many arrive at once, while a right
    password still costs the address nothing.
    """
    await _take(client, _login_key(ip), MAX_FAILURES, WINDOW, "auth.rate_limited")
    attempt = Guess()
    try:
        yield attempt
    finally:
        if not attempt.was_wrong:
            await give_back(client, _login_key(ip))


async def guard_signup(client: Redis, ip: str, max_attempts: int) -> None:
    """Count one signup attempt, or refuse it, before anything else is done.

    Counted **before** the outcome is known, and regardless of it: counting
    only successes would let someone probe addresses for free, and that is the
    same enumeration the silent response exists to prevent.
    """
    await _take(client, _signup_key(ip), max_attempts, SIGNUP_WINDOW, "auth.signup_rate_limited")


async def may_email(client: Redis, email: str) -> bool:
    """Whether this address may be sent one more code or notice this hour, and
    counts it if so. **Answers rather than raises**: the caller says 202 either
    way, because a refusal here that the caller could see would be a way to ask
    about the address."""
    try:
        await _take(
            client,
            _address_key(email),
            MAX_EMAILS_PER_ADDRESS,
            EMAILS_WINDOW,
            "auth.address_email_limited",
        )
    except TooManyRequestsError:
        return False
    return True


async def cooled_down(client: Redis, kind: str, email: str) -> bool:
    """Whether this address may be sent a `kind` code now, and starts its
    wait if so. **Answers rather than raises**, for the reason `may_email`
    does. Checked before `may_email`, so a click inside the minute does not
    spend the hour's allowance.

    **Fails closed**, like every other count here: a code that cannot be held
    back is one this exists to stop."""
    try:
        started = await client.set(
            _cooldown_key(kind, email),
            "1",
            nx=True,
            ex=int(CODE_COOLDOWN.total_seconds()),
        )
    except RedisError:
        logger.warning("code cooldown unavailable", extra={"event": "rate_limit.unavailable"})
        raise ServiceUnavailableError(_CANNOT_CHECK) from None
    return bool(started)


async def guard_anonymous_resend(client: Redis, ip: str) -> None:
    """Count one request, or refuse it, before an address is even looked up,
    so it is counted whether or not the address turns out to exist.

    Keyed on the caller rather than on what they typed: counting per address
    would make "is this one limited yet?" a way to ask whether it has an
    account, which is the whole thing the 202 exists to hide.
    """
    await _take(
        client,
        _anonymous_resend_key(ip),
        MAX_ANONYMOUS_RESENDS,
        EMAILS_WINDOW,
        "auth.resend_rate_limited",
    )


async def guard_reset_request(client: Redis, ip: str) -> None:
    """Count one request, or refuse it, before an address is looked up, for
    the reason `guard_anonymous_resend` does: counted on the caller, never the
    address. The same allowance, since it is the same kind of request."""
    await _take(
        client,
        _reset_request_key(ip),
        MAX_ANONYMOUS_RESENDS,
        EMAILS_WINDOW,
        "auth.reset_rate_limited",
    )
