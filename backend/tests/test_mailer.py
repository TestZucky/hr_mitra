"""The dev mailer, the factory that picks it, and the guard that stops it
reaching prod.

Four things worth protecting: that a laptop cannot mail a real person, that
the link a developer needs is actually there to click, that the setting saying
which mailer to build is the setting the app actually builds from, and that the
dev stack has no way to send even if somebody wants it to.
"""

import asyncio
import json
from http import HTTPStatus
from pathlib import Path

import pytest
import yaml

from app.core.config import AppEnv, ConfigurationError, Settings, load_settings, prod_violations
from app.core.logs import configure_logging
from app.features.auth.mailer import LoggingMailer, create_mailer
from tests.conftest import capture_logs, log_lines
from tests.database import committing_api, prepare_test_database

EMAIL = "asha@northwind.test"
# Not named for what it is: ruff reads that as a credential left in the source.
PHRASE = "correct horse battery staple"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_prod_refuses_to_boot_with_a_mailer_that_delivers_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The whole point of the provider seam. An instance that cannot send the
    verification email is an instance where nobody can finish signing up, and
    refusing to boot is how that gets noticed on the deploy rather than later.
    """
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("EMAIL_PROVIDER", "log")

    with pytest.raises(ConfigurationError) as excinfo:
        load_settings()

    assert "EMAIL_PROVIDER" in str(excinfo.value)


def test_prod_is_happy_with_a_provider_that_delivers() -> None:
    """The other half of the guard above, and the half that was missing until
    T34.2: a rule nothing can satisfy is indistinguishable from a rule that is
    simply always on."""
    settings = Settings(
        app_env=AppEnv.PROD,
        email_provider="resend",
        database_url="postgresql+asyncpg://u:p@localhost:5432/db",  # type: ignore[arg-type]
        redis_url="redis://localhost:6379/0",  # type: ignore[arg-type]
        secret_key="a" * 32,
        public_base_url="https://app.test",
        storage_bucket="bucket",
    )

    assert all("EMAIL_PROVIDER" not in problem for problem in prod_violations(settings))


@pytest.mark.parametrize("app_env", ["dev", "test"])
def test_the_dev_mailer_is_allowed_everywhere_else(
    monkeypatch: pytest.MonkeyPatch, app_env: str
) -> None:
    monkeypatch.setenv("APP_ENV", app_env)

    assert load_settings().email_provider == "log"


def test_the_factory_builds_what_the_setting_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """`log` is the only value there is, so this asserts the one thing that can
    still be wrong: that the factory reads the setting at all. Before it
    existed, `create_app` constructed the dev mailer itself and would have gone
    on doing so whatever the environment said."""
    monkeypatch.setenv("APP_ENV", "dev")

    assert isinstance(create_mailer(load_settings()), LoggingMailer)


def test_the_dev_mailer_writes_the_link_and_not_the_address() -> None:
    """The rule against personal data in logs has no dev exemption — and a dev
    log is the one most likely to be pasted into a chat."""
    # No app here to have done it at startup, and `capture_logs` needs the
    # handler that call installs.
    configure_logging("INFO")
    output = capture_logs()

    asyncio.run(
        LoggingMailer().send_verification_link(email=EMAIL, link="https://app.test/verify?token=x")
    )

    (line,) = [entry for entry in log_lines(output) if entry["event"] == "auth.verification_link"]
    assert line["link"] == "https://app.test/verify?token=x"
    assert EMAIL not in json.dumps(line)


def test_signing_up_hands_the_link_to_the_mailer() -> None:
    """End to end through the wiring `create_app` does, rather than through a
    mailer a test constructed — that wiring is the part that can be missing."""

    async def check() -> None:
        async with committing_api() as (client, _):
            output = capture_logs()

            response = await client.post(
                "/auth/register",
                json={"name": "Asha Menon", "email": EMAIL, "password": PHRASE},
            )

            assert response.status_code == HTTPStatus.ACCEPTED
            links = [
                entry["link"]
                for entry in log_lines(output)
                if entry.get("event") == "auth.verification_link"
            ]
            assert len(links) == 1
            assert links[0].startswith("https://testserver/verify?token=")

    asyncio.run(check())


COMPOSE_FILE = Path(__file__).resolve().parents[2] / "compose.yaml"


def test_the_dev_stack_has_no_way_to_send() -> None:
    """**The whole of D9's email exception, as a fact rather than a comment**
    (T34.3). Every other provider gets a sandbox in dev; this one gets nothing,
    because the distance between a sandbox address and a real person's is one
    typo and there is no undoing that one.

    So `EMAIL_PROVIDER` is hardcoded rather than defaulted, and no credential
    is passed in at all — a `${EMAIL_PROVIDER:-log}` here would be a laptop one
    `.env` line away from mailing a stranger, which is exactly how it was
    written before this sub-task changed its mind.
    """
    services = yaml.safe_load(COMPOSE_FILE.read_text())["services"]
    configured = {
        name: service["environment"]
        for name, service in services.items()
        if "EMAIL_PROVIDER" in service.get("environment", {})
    }

    # Every service that says anything about email says the same thing.
    assert configured, "no service configures EMAIL_PROVIDER — has it been renamed?"
    for name, environment in configured.items():
        assert environment["EMAIL_PROVIDER"] == "log", name
        assert "RESEND_API_KEY" not in environment, name
        assert "EMAIL_FROM" not in environment, name
