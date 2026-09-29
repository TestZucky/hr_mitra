"""The real mailer, against a transport that never leaves the process (T34.2).

What is worth protecting here is not that a JSON body is assembled, it is the
policy around it: the provider's key and sender are required rather than
assumed, a refusal is a `MailerError` and not a crash, the address stays out of
everything we keep, and the code is really in what gets sent.

A mock transport rather than a mocked client: patching `post` would assert that
we call the method we call, and would pass just as happily with the endpoint or
the credential wrong.
"""

import asyncio
import json

import httpx2
import pytest
from pydantic import SecretStr

from app.core.config import AppEnv, ConfigurationError, Settings
from app.core.logs import configure_logging
from app.core.mailer import (
    RESEND_ENDPOINT,
    LoggingMailer,
    MailerError,
    ResendMailer,
    create_mailer,
)
from tests.conftest import capture_logs, log_lines

EMAIL = "asha@northwind.test"
CODE = "042917"
SENDER = "HR Mitra <noreply@hrmitra.test>"
KEY = "re_test_not_a_real_one"


def _mailer(response: httpx2.Response) -> tuple[ResendMailer, list[httpx2.Request]]:
    """A mailer whose provider answers with `response`, and the requests it saw."""
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return response

    client = httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {KEY}"},
        transport=httpx2.MockTransport(handler),
    )
    return ResendMailer(client, sender=SENDER), seen


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": AppEnv.DEV,
        "database_url": "postgresql+asyncpg://u:p@localhost:5432/db",
        "redis_url": "redis://localhost:6379/0",
        "secret_key": "a" * 32,
        "public_base_url": "https://app.test",
        "storage_bucket": "bucket",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_the_send_carries_the_code_the_key_and_one_recipient() -> None:
    """The three things a send is. A body that assembles and reaches the wrong
    URL, or arrives unauthenticated, is a send that silently never happens."""
    mailer, seen = _mailer(httpx2.Response(200, json={"id": "msg_1"}))

    asyncio.run(mailer.send_verification_code(email=EMAIL, code=CODE, minutes=30))

    (request,) = seen
    assert str(request.url) == RESEND_ENDPOINT
    assert request.headers["authorization"] == f"Bearer {KEY}"
    body = json.loads(request.content)
    assert body["to"] == [EMAIL]
    assert body["from"] == SENDER
    # Both bodies, because a mail client shows whichever it can, and a code
    # missing from one of them is a dead email for whoever reads that one.
    assert CODE in body["text"]
    assert CODE in body["html"]


@pytest.mark.parametrize("status", [401, 422, 429, 500])
def test_a_refused_send_is_a_mailer_error_naming_the_status(status: int) -> None:
    """Not a crash: `service.py` decides what a failed send costs, and it can
    only do that if this arrives as something catchable. The status is in the
    message because it is the one thing that says what to do next, 401 is a
    key to fix, 422 a sender the domain does not own, 429 the daily cap."""
    mailer, _ = _mailer(httpx2.Response(status, json={"message": "no"}))

    with pytest.raises(MailerError) as excinfo:
        asyncio.run(mailer.send_verification_code(email=EMAIL, code=CODE, minutes=30))

    assert str(status) in str(excinfo.value)


def test_a_provider_that_cannot_be_reached_is_the_same_kind_of_failure() -> None:
    """A connection that never opens and a provider that says no are one thing
    to the caller: the email did not go."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("nothing listening")

    mailer = ResendMailer(
        httpx2.AsyncClient(transport=httpx2.MockTransport(handler)), sender=SENDER
    )

    with pytest.raises(MailerError):
        asyncio.run(mailer.send_verification_code(email=EMAIL, code=CODE, minutes=30))


def test_a_failed_send_does_not_log_the_address() -> None:
    """The rule against personal data in logs, on the path most likely to be
    read: a provider failure is the line somebody pastes into a chat while
    asking why signups are broken."""
    configure_logging("INFO")
    output = capture_logs()
    mailer, _ = _mailer(httpx2.Response(422, json={"message": f"invalid to: {EMAIL}"}))

    with pytest.raises(MailerError):
        asyncio.run(mailer.send_verification_code(email=EMAIL, code=CODE, minutes=30))

    (line,) = [
        entry for entry in log_lines(output) if entry["event"] == "auth.verification_email_failed"
    ]
    assert line["status"] == 422
    # Not the provider's body either, which quoted the address straight back.
    assert EMAIL not in json.dumps(line)


def test_the_factory_builds_the_real_mailer_when_the_setting_says_so() -> None:
    settings = _settings(email_provider="resend", resend_api_key=SecretStr(KEY), email_from=SENDER)

    assert isinstance(create_mailer(settings), ResendMailer)


def test_log_is_still_what_a_key_alone_gets_you() -> None:
    """A key in the environment is not a decision to send. `EMAIL_PROVIDER` is,
    which is what keeps a developer's stack from mailing anyone by accident."""
    settings = _settings(resend_api_key=SecretStr(KEY), email_from=SENDER)

    assert isinstance(create_mailer(settings), LoggingMailer)


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, "RESEND_API_KEY"),
        ({"resend_api_key": SecretStr("")}, "RESEND_API_KEY"),
        ({"resend_api_key": SecretStr(KEY), "email_from": ""}, "EMAIL_FROM"),
        ({"resend_api_key": SecretStr(KEY)}, "EMAIL_FROM"),
    ],
)
def test_resend_without_its_credentials_refuses_to_start(
    overrides: dict[str, object], expected: str
) -> None:
    """**Blank counts as missing.** A declared-and-empty variable is the
    ordinary way a value goes missing, and this is the third place with that
    shape, the model key and the Sentry DSN both got here by a blank value
    being read as a configured one. Failing at startup is what keeps the
    failure off the first stranger who tries to sign up."""
    with pytest.raises(ConfigurationError) as excinfo:
        create_mailer(_settings(email_provider="resend", **overrides))

    assert expected in str(excinfo.value)


def test_the_sign_in_code_email_carries_the_code_and_no_link() -> None:
    """An owner's code (D22): in both bodies, to one recipient, and no link,
    since an email asking for a code while offering a button is what phishing
    looks like."""
    mailer, seen = _mailer(httpx2.Response(200, json={"id": "msg_2"}))

    asyncio.run(mailer.send_sign_in_code(email=EMAIL, code="042917", minutes=10))

    (request,) = seen
    body = json.loads(request.content)
    assert body["to"] == [EMAIL]
    assert "042917" in body["text"]
    assert "042917" in body["html"]
    assert "http" not in body["text"]


def test_the_welcome_email_links_the_app_and_keeps_a_typed_name_as_text() -> None:
    """The name is whatever the signup form was given, so markup in it must
    reach the reader as text, and the free plan's numbers are the ones passed."""
    mailer, seen = _mailer(httpx2.Response(200, json={"id": "msg_3"}))

    asyncio.run(
        mailer.send_welcome(
            email=EMAIL,
            name="<b>Asha</b>",
            link="https://app.test/overview",
            cvs=50,
            openings=5,
            phone_screens=5,
        )
    )

    (request,) = seen
    body = json.loads(request.content)
    assert body["to"] == [EMAIL]
    assert "https://app.test/overview" in body["html"]
    assert "&lt;b&gt;Asha&lt;/b&gt;" in body["html"]
    assert "<b>Asha</b>" not in body["html"]
    assert "50 CVs, 5 openings and 5 AI" in body["text"]
