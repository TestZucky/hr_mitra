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
from datetime import timedelta

from redis.asyncio import Redis

from app.core.errors import TooManyRequestsError
from app.core.rate_limit import check, count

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

_REFUSED = "Too many attempts. Try again shortly."

# What the caller is told when the counters cannot be read. Deliberately the
# same shape of answer as any other outage, and deliberately not a login.
_CANNOT_CHECK = "Sign-in is briefly unavailable. Try again shortly."


def _login_key(ip: str) -> str:
    return f"login:failures:{ip}"


def _signup_key(ip: str) -> str:
    return f"signup:attempts:{ip}"


def _address_key(email: str) -> str:
    # Hashed: a rate-limit key is not where an address should be readable.
    return f"auth:emails:{hashlib.sha256(email.strip().lower().encode()).hexdigest()}"


def _reset_request_key(ip: str) -> str:
    return f"auth:reset-requests:ip:{ip}"


def _anonymous_resend_key(ip: str) -> str:
    return f"verification:resends:ip:{ip}"


async def guard(client: Redis, ip: str) -> None:
    """Refuse before a password is checked, so a blocked address costs no Argon2."""
    await check(
        client,
        _login_key(ip),
        MAX_FAILURES,
        "auth.rate_limited",
        refused=_REFUSED,
        unavailable=_CANNOT_CHECK,
    )


async def record_failure(client: Redis, ip: str) -> None:
    """Count one wrong password against the address it came from."""
    await count(client, _login_key(ip), WINDOW)


async def guard_signup(client: Redis, ip: str, max_attempts: int) -> None:
    """Refuse before an account is made, so a blocked address costs no Argon2."""
    await check(
        client,
        _signup_key(ip),
        max_attempts,
        "auth.signup_rate_limited",
        refused=_REFUSED,
        unavailable=_CANNOT_CHECK,
    )


async def may_email(client: Redis, email: str) -> bool:
    """Whether this address may be sent one more code or notice this hour, and
    counts it if so. **Answers rather than raises**: the caller says 202 either
    way, because a refusal here that the caller could see would be a way to ask
    about the address."""
    try:
        await check(
            client,
            _address_key(email),
            MAX_EMAILS_PER_ADDRESS,
            "auth.address_email_limited",
            refused=_REFUSED,
            unavailable=_CANNOT_CHECK,
        )
    except TooManyRequestsError:
        return False
    await count(client, _address_key(email), EMAILS_WINDOW)
    return True


async def record_signup(client: Redis, ip: str) -> None:
    """Count one signup attempt, taken address or not.

    Counted **before** the outcome is known, and regardless of it: counting
    only successes would let someone probe addresses for free, and that is the
    same enumeration the silent response exists to prevent.
    """
    await count(client, _signup_key(ip), SIGNUP_WINDOW)


async def guard_anonymous_resend(client: Redis, ip: str) -> None:
    """Refuse before an address is even looked up.

    Keyed on the caller rather than on what they typed: counting per address
    would make "is this one limited yet?" a way to ask whether it has an
    account, which is the whole thing the 202 exists to hide.
    """
    await check(
        client,
        _anonymous_resend_key(ip),
        MAX_ANONYMOUS_RESENDS,
        "auth.resend_rate_limited",
        refused=_REFUSED,
        unavailable=_CANNOT_CHECK,
    )


async def record_anonymous_resend(client: Redis, ip: str) -> None:
    """Count one request, whether or not the address turned out to exist."""
    await count(client, _anonymous_resend_key(ip), EMAILS_WINDOW)


async def guard_reset_request(client: Redis, ip: str) -> None:
    """Refuse before an address is looked up, for the reason
    `guard_anonymous_resend` does: counted on the caller, never the address.
    The same allowance, since it is the same kind of request."""
    await check(
        client,
        _reset_request_key(ip),
        MAX_ANONYMOUS_RESENDS,
        "auth.reset_rate_limited",
        refused=_REFUSED,
        unavailable=_CANNOT_CHECK,
    )


async def record_reset_request(client: Redis, ip: str) -> None:
    """Count one request, whether or not the address turned out to exist."""
    await count(client, _reset_request_key(ip), EMAILS_WINDOW)
