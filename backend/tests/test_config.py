from pathlib import Path

import pytest
from pydantic import SecretStr

from app.core.config import (
    DEV_SECRET_KEY,
    AppEnv,
    ConfigurationError,
    Settings,
    load_settings,
    prod_violations,
)


def test_invalid_value_fails_naming_the_variable_but_not_the_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOCS_ENABLED", "s3cret-typo")

    with pytest.raises(ConfigurationError) as excinfo:
        load_settings()

    assert "DOCS_ENABLED" in str(excinfo.value)
    assert "s3cret-typo" not in str(excinfo.value)


def test_the_environment_defaults_to_prod(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The strict one. An environment that says nothing gets the guards, rather
    than a deploy that forgot `APP_ENV` quietly running unguarded."""
    monkeypatch.delenv("APP_ENV")
    # Settings also reads `.env` from the working directory, so run somewhere
    # that has none, otherwise a developer's own `.env` answers for prod.
    monkeypatch.chdir(tmp_path)

    assert Settings().app_env is AppEnv.PROD


@pytest.mark.parametrize(
    ("variable", "value", "expected"),
    [
        ("DOCS_ENABLED", "true", "DOCS_ENABLED"),
        ("LOG_LEVEL", "DEBUG", "LOG_LEVEL"),
        # A prod instance on the fake client would screen every CV against a
        # script, a decision the HR would read as the model's.
        ("LLM_PROVIDER", "fake", "LLM_PROVIDER"),
        # A prod instance signing with the throwaway key would hand out links
        # real GCS rejects, and one pointed at the emulator would put real CVs in
        # a fake store that forgets them.
        ("STORAGE_SIGNER", "dev-key", "STORAGE_SIGNER"),
        ("STORAGE_API_ENDPOINT", "http://127.0.0.1:14443", "STORAGE_API_ENDPOINT"),
        # Dev sets this in the hundreds so a form can be tested; that number in
        # prod means dev's configuration has been deployed.
        ("SIGNUP_MAX_ATTEMPTS", "500", "SIGNUP_MAX_ATTEMPTS"),
        # Without it a script signs up in bulk and spends the day's email
        # allowance, interview links included. Blank is the usual way it is lost.
        ("TURNSTILE_SECRET_KEY", "", "TURNSTILE_SECRET_KEY"),
    ],
)
def test_prod_refuses_to_boot_with_a_dev_convenience_left_on(
    monkeypatch: pytest.MonkeyPatch, variable: str, value: str, expected: str
) -> None:
    """Refusing to boot is the safe failure: the previous revision keeps serving,
    where booting with the schema published or debug logging on does not."""
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv(variable, value)

    with pytest.raises(ConfigurationError) as excinfo:
        load_settings()

    assert "prod" in str(excinfo.value)
    assert expected in str(excinfo.value)


def _prod(**overrides: object) -> Settings:
    """Prod with every value these checks look at set the way a real deploy
    sets it, so each case below changes one thing and nothing else answers."""
    values: dict[str, object] = {
        "app_env": AppEnv.PROD,
        "metrics_token": SecretStr("m" * 64),
        "secret_key": "a-real-secret-that-is-long-enough-for-prod",
        "public_base_url": "https://hr.example",
        "cors_allowed_origins": ["https://hr.example"],
        "trusted_proxy_cidrs": ["172.31.71.10/32"],
    }
    return Settings(**(values | overrides))  # type: ignore[arg-type]


# The variables the cases below are about. Other checks still fire on `_prod()`
# (a test process has no Sentry DSN and a dev-key signer), so each case looks
# only for its own variable.
_CHECKED = (
    "METRICS_TOKEN",
    "SECRET_KEY",
    "PUBLIC_BASE_URL",
    "CORS_ALLOWED_ORIGINS",
    "TRUSTED_PROXY",
)


def test_a_real_prod_configuration_passes_these_checks() -> None:
    problems = prod_violations(_prod())

    assert not [problem for problem in problems if problem.startswith(_CHECKED)]


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        # Blank is a token anybody can send, the same as none.
        ({"metrics_token": None}, "METRICS_TOKEN"),
        ({"metrics_token": SecretStr("   ")}, "METRICS_TOKEN"),
        ({"metrics_token": SecretStr("hunter2")}, "METRICS_TOKEN"),
        # Printed in `.env.example` and compose, so it signs nothing.
        ({"secret_key": DEV_SECRET_KEY}, "SECRET_KEY"),
        ({"public_base_url": "http://hr.example"}, "PUBLIC_BASE_URL"),
        (
            {"cors_allowed_origins": ["https://hr.example", "http://hr.example"]},
            "CORS_ALLOWED_ORIGINS",
        ),
        # Empty counts the proxy; everything believes every caller.
        ({"trusted_proxy_cidrs": []}, "TRUSTED_PROXY_CIDRS"),
        ({"trusted_proxy_cidrs": ["10.0.0.0/8", "0.0.0.0/0"]}, "TRUSTED_PROXY_CIDRS"),
        ({"trusted_proxy_cidrs": ["::/0"]}, "TRUSTED_PROXY_CIDRS"),
        # Every address, in halves, is still every address.
        ({"trusted_proxy_cidrs": ["0.0.0.0/1", "128.0.0.0/1"]}, "TRUSTED_PROXY_CIDRS"),
        ({"trusted_proxy_cidrs": ["35.191.0.0/16"]}, "TRUSTED_PROXY_CIDRS"),
    ],
    ids=[
        "no metrics token",
        "blank metrics token",
        "short metrics token",
        "dev secret key",
        "plain http base url",
        "plain http origin",
        "no trusted proxy",
        "every IPv4 address trusted",
        "every IPv6 address trusted",
        "every IPv4 address trusted in halves",
        "a public range trusted",
    ],
)
def test_prod_refuses_a_weak_or_insecure_value(overrides: dict[str, object], expected: str) -> None:
    """Each one boots and works, which is what makes it dangerous: nothing
    fails until somebody leans on the gap."""
    problems = prod_violations(_prod(**overrides))

    assert any(problem.startswith(expected) for problem in problems)


def test_prod_accepts_the_iam_signer_with_an_account() -> None:
    """The signer prod is meant to run with, so neither storage check fires."""
    problems = prod_violations(_prod(storage_signer="iam", storage_signing_account="vm@p.iam"))

    assert not [problem for problem in problems if problem.startswith("STORAGE_SIGN")]


def test_prod_refuses_the_iam_signer_with_no_account_to_sign_as() -> None:
    problems = prod_violations(_prod(storage_signer="iam"))

    assert any(problem.startswith("STORAGE_SIGNING_ACCOUNT") for problem in problems)


@pytest.mark.parametrize("app_env", ["dev", "test"])
def test_the_same_configuration_is_allowed_outside_prod(
    monkeypatch: pytest.MonkeyPatch, app_env: str
) -> None:
    """Dev is where the docs and the debug logs are supposed to be."""
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("DOCS_ENABLED", "true")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    settings = load_settings()

    assert settings.docs_enabled is True
    assert settings.log_level == "DEBUG"


def test_the_suite_runs_on_its_own_configuration_not_the_developers() -> None:
    """`conftest.py` overwrites these rather than defaulting them.

    Fails exactly when it matters: on a machine where one of them is exported
    and `conftest` has gone back to `setdefault`. That combination used to make
    the verification tests sign with one key and check against another, which
    reads as four unrelated failures.
    """
    settings = Settings()

    assert settings.app_env is AppEnv.TEST
    assert str(settings.public_base_url) == "https://testserver"
    assert settings.secret_key.endswith("-long-enough")


def test_the_openai_key_is_optional(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Nothing reads it until T12, so an environment without one is valid.

    **Both the variable and `.env` have to be out of the way.** `Settings` reads
    that file too, so a developer who has put a real key in theirs, which is
    where it is supposed to go, would otherwise fail this. That is the same
    leak `conftest.py` exists to stop, arriving through a file rather than an
    export.
    """
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)

    assert Settings().openai_api_key is None


def test_the_openai_key_is_not_printable(monkeypatch: pytest.MonkeyPatch) -> None:
    """`SecretStr` because it is handed to a third-party library, and a
    credential that reaches a traceback or a log costs money as well as data."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-not-a-real-key")

    key = Settings().openai_api_key

    assert key is not None
    assert "sk-not-a-real-key" not in repr(key)
    assert key.get_secret_value() == "sk-not-a-real-key"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Asha@Northwind.test, raj@bluepeak.test,", {"asha@northwind.test", "raj@bluepeak.test"}),
        # Blank is nobody, never everybody (D19).
        ("", set()),
        (" , ", set()),
    ],
    ids=["a list", "empty", "only separators"],
)
def test_owner_emails_is_a_lowercased_list(
    monkeypatch: pytest.MonkeyPatch, value: str, expected: set[str]
) -> None:
    monkeypatch.setenv("OWNER_EMAILS", value)

    assert Settings().owner_emails == expected


def test_a_blank_model_price_is_unset_rather_than_a_crash(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Compose forwards the prices as `${…:-}`, so an `.env` that sets none hands
    the containers an empty string. That has to mean "not priced", a service
    that refuses to start over it would take screening down with it."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_INPUT_PRICE_PER_MTOK", "")
    monkeypatch.setenv("OPENAI_OUTPUT_PRICE_PER_MTOK", "0.8")

    settings = Settings(app_env=AppEnv.DEV)

    assert settings.openai_input_price_per_mtok is None
    assert settings.openai_output_price_per_mtok == 0.8
