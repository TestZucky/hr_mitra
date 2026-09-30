"""Proof that a request came from a real browser: Cloudflare Turnstile.

Signup, "send a new code" and "forgot password" each send an email to an
address the caller typed, so a script can spend the day's email allowance
(Resend's free 100) and every interview link after it. The page runs
Cloudflare's check and sends the token it gets; before anything is emailed the
API asks Cloudflare whether that token is real, unused and for this site
(`.claude/docs/production-readiness.md`, "Turnstile").

Chosen once in `app/main.py` like the mailer: the real check when
`TURNSTILE_SECRET_KEY` is set, which prod requires, and none at all otherwise,
which is local and the tests.
"""

import logging
from typing import Annotated, Protocol

import httpx2
from fastapi import Depends, Request

from app.core.config import Settings
from app.core.errors import UnprocessableError

logger = logging.getLogger(__name__)

SITEVERIFY_ENDPOINT = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

# A person is waiting on the form; Cloudflare normally answers in well under a
# second, and one that has not in this long is having an outage.
REQUEST_TIMEOUT_SECONDS = 5.0

# Cloudflare's tokens are at most 2048 characters.
MAX_TOKEN_LENGTH = 2048

HUMAN_CHECK_FAILED = "HUMAN_CHECK_FAILED"


class HumanCheck(Protocol):
    async def passes(self, token: str | None, *, ip: str) -> bool:
        """Whether `token` proves a real browser sent this request."""
        ...


class NoHumanCheck:
    """**Local and tests.** Believes every request, so a laptop needs no
    Cloudflare account. Prod refuses to boot without the real one."""

    async def passes(self, token: str | None, *, ip: str) -> bool:
        return True


class TurnstileCheck:
    """Asks Cloudflare's siteverify whether the page's token is real.

    Takes its HTTP client rather than building one, like `ResendMailer`, so a
    test hands in a transport that answers without a network.
    """

    def __init__(self, client: httpx2.AsyncClient, *, secret: str) -> None:
        self._client = client
        self._secret = secret

    async def passes(self, token: str | None, *, ip: str) -> bool:
        if not token:
            return False
        try:
            response = await self._client.post(
                SITEVERIFY_ENDPOINT,
                data={"secret": self._secret, "response": token, "remoteip": ip},
            )
            response.raise_for_status()
            outcome = response.json()
        except (httpx2.HTTPError, ValueError) as exc:
            # **Fails open.** Cloudflare down would otherwise stop every real
            # signup; the daily cap on auth emails is the fuse for whatever gets
            # through while it is, and this line says it happened.
            logger.error(
                "Turnstile could not be asked, request let through",
                extra={"event": "turnstile.unavailable", "error": type(exc).__name__},
            )
            return True
        if outcome.get("success") is True:
            return True
        logger.info(
            "Turnstile refused a token",
            extra={"event": "turnstile.refused", "codes": outcome.get("error-codes", [])},
        )
        return False


def create_human_check(settings: Settings) -> HumanCheck:
    """The check this instance uses, chosen once from configuration. Blank
    counts as unset, for the reason `create_mailer` gives."""
    secret = settings.turnstile_secret_key
    if secret is None or not secret.get_secret_value():
        return NoHumanCheck()
    return TurnstileCheck(
        httpx2.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS), secret=secret.get_secret_value()
    )


async def human_check_of(request: Request) -> HumanCheck:
    """The instance's check, chosen at startup in `app/main.py`."""
    check: HumanCheck = request.app.state.human_check
    return check


HumanCheckDep = Annotated[HumanCheck, Depends(human_check_of)]


async def require_human(check: HumanCheck, token: str | None, *, ip: str) -> None:
    """Refuse the request unless `token` passes. Before anything is sent or
    counted, so a refused request costs nothing but this call."""
    if not await check.passes(token, ip=ip):
        raise UnprocessableError(
            "We couldn't confirm you're not a bot. Wait for the check to finish, then try again.",
            code=HUMAN_CHECK_FAILED,
        )
