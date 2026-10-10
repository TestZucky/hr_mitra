"""Turnstile (production readiness, stage 2): signup, "send a new code" and
"forgot password" email nobody until a real browser has been shown to send
them.

Cloudflare is a mock transport, for the reason `test_mailer_resend.py` gives:
patching `post` would pass just as happily with the endpoint or the secret
wrong. The endpoints are tested with a check that refuses, since the default
harness, like a laptop, has none.
"""

import asyncio
from http import HTTPStatus
from urllib.parse import parse_qs

import httpx2
import pytest
from pydantic import SecretStr

from app.core.config import AppEnv, Settings
from app.core.logs import configure_logging
from app.core.turnstile import (
    HUMAN_CHECK_FAILED,
    SITEVERIFY_ENDPOINT,
    NoHumanCheck,
    TurnstileCheck,
    create_human_check,
)
from tests.conftest import capture_logs, log_lines
from tests.database import Inbox, committing_api, prepare_test_database

SECRET = "0x-turnstile-test-secret"  # noqa: S105 (a test value)
IP = "203.0.113.7"
EMAIL = "asha@northwind.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    prepare_test_database()


def _check(response: httpx2.Response | Exception) -> tuple[TurnstileCheck, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        if isinstance(response, Exception):
            raise response
        return response

    client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    return TurnstileCheck(client, secret=SECRET), seen


def test_a_token_cloudflare_accepts_passes_and_is_asked_about_properly() -> None:
    check, seen = _check(httpx2.Response(200, json={"success": True}))

    assert asyncio.run(check.passes("token-from-the-page", ip=IP)) is True

    [request] = seen
    assert str(request.url) == SITEVERIFY_ENDPOINT
    assert parse_qs(request.content.decode()) == {
        "secret": [SECRET],
        "response": ["token-from-the-page"],
        "remoteip": [IP],
    }


def test_a_token_cloudflare_refuses_does_not_pass() -> None:
    check, _ = _check(
        httpx2.Response(200, json={"success": False, "error-codes": ["timeout-or-duplicate"]})
    )

    assert asyncio.run(check.passes("used-before", ip=IP)) is False


def test_no_token_does_not_pass_and_asks_nobody() -> None:
    """A script posting straight to the API has no token at all."""
    check, seen = _check(httpx2.Response(200, json={"success": True}))

    assert asyncio.run(check.passes(None, ip=IP)) is False
    assert asyncio.run(check.passes("", ip=IP)) is False
    assert seen == []


@pytest.mark.parametrize(
    "answer",
    [httpx2.Response(503), httpx2.ConnectError("down"), httpx2.Response(200, text="not json")],
    ids=["cloudflare errors", "cloudflare unreachable", "garbled answer"],
)
def test_cloudflare_being_down_lets_the_request_through_and_says_so(
    answer: httpx2.Response | Exception,
) -> None:
    """Failing open: an outage must not stop every real signup. The daily cap
    on auth emails bounds what gets through meanwhile."""
    configure_logging("INFO")
    stream = capture_logs()
    check, _ = _check(answer)

    assert asyncio.run(check.passes("token", ip=IP)) is True

    assert any(line.get("event") == "turnstile.unavailable" for line in log_lines(stream))


def _settings(secret: str | None) -> Settings:
    return Settings(
        app_env=AppEnv.TEST,
        turnstile_secret_key=SecretStr(secret) if secret is not None else None,
    )


@pytest.mark.parametrize(("secret", "expected"), [(None, NoHumanCheck), ("", NoHumanCheck)])
def test_no_secret_means_no_check(secret: str | None, expected: type) -> None:
    """A laptop has no Cloudflare account; blank is unset, as for the mailer."""
    assert isinstance(create_human_check(_settings(secret)), expected)


def test_a_secret_means_the_real_check() -> None:
    assert isinstance(create_human_check(_settings(SECRET)), TurnstileCheck)


class Refuses:
    """A check no request passes, standing in for Cloudflare saying no."""

    async def passes(self, token: str | None, *, ip: str) -> bool:
        return False


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (
            "/auth/register",
            {"name": "Asha Menon", "email": EMAIL, "password": "a-Long-pass-9!", "country": "IN"},
        ),
        ("/auth/resend-verification", {"email": EMAIL}),
        ("/auth/password-reset", {"email": EMAIL}),
    ],
    ids=["signup", "send a new code", "forgot password"],
)
def test_each_emailing_endpoint_refuses_a_failed_check_and_sends_nothing(
    path: str, body: dict[str, str]
) -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox, human_check=Refuses()) as (client, _):
            response = await client.post(path, json=body | {"turnstileToken": "bad"})

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert response.json()["code"] == HUMAN_CHECK_FAILED
        assert inbox.verification_codes == []
        assert inbox.reset_codes == []

    asyncio.run(check())
