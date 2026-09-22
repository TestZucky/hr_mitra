from collections.abc import Callable
from pathlib import Path

import pytest

from app import dev_reset, seed
from app.core.config import AppEnv, ConfigurationError, Settings, require_dev


@pytest.mark.parametrize("app_env", [AppEnv.PROD, AppEnv.TEST])
def test_the_dev_only_commands_are_refused_elsewhere(app_env: AppEnv) -> None:
    """The whole point of the guard. `test` is refused as well as `prod`: the
    suite must not be able to empty a real database either."""
    with pytest.raises(ConfigurationError) as excinfo:
        require_dev(Settings(app_env=app_env), "dev-reset")

    assert "dev-reset" in str(excinfo.value)
    assert str(app_env) in str(excinfo.value)


def test_the_dev_only_commands_are_allowed_in_dev() -> None:
    require_dev(Settings(app_env=AppEnv.DEV), "dev-reset")


@pytest.mark.parametrize("command", [seed.main, dev_reset.main])
def test_each_command_exits_rather_than_touching_the_database(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, command: Callable[[], None]
) -> None:
    """Both entrypoints have to refuse, not just the shared check — `dev-reset`
    especially, because its first real action drops every table.

    Nothing is stubbed here: if the guard were missing, this test would try to
    reach the database in `DATABASE_URL` and fail loudly rather than pass.

    `test` rather than `prod`, since T06.4b: **no** prod configuration is valid
    while `EMAIL_PROVIDER` has no real value, so in prod these commands exit at
    the configuration guard before the dev-only one is reached. They still
    refuse — but `test` is the environment that proves *this* guard refuses.
    """
    monkeypatch.setenv("APP_ENV", "test")
    # Somewhere with no `.env`, so a developer's own DOCS_ENABLED=true cannot
    # make the *prod* guard fire first and pass this test for the wrong reason.
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SystemExit) as excinfo:
        command()

    assert "APP_ENV is test" in str(excinfo.value)


def test_the_demo_data_stays_inside_the_reserved_test_domain() -> None:
    """`.test` can never resolve, so a stray email in dev cannot reach a person.
    Worth asserting: a plausible-looking address is easy to paste in by hand."""
    assert all(demo.email.endswith(".test") for demo in seed.DEMO_HRS)


def test_the_demo_hrs_can_actually_sign_in() -> None:
    """A demo account with no password is one nobody can use the product with,
    which defeats the point of seeding dev at all."""
    assert seed.DEMO_PASSWORD


def test_there_are_two_demo_hrs_each_with_jobs() -> None:
    """One tenant cannot show that one HR does not see another's jobs (D10),
    which is the reason the seed exists in this shape at all."""
    assert len(seed.DEMO_HRS) == 2
    assert all(demo.jobs for demo in seed.DEMO_HRS)


def test_a_reset_seeds_nothing() -> None:
    """**"Rebuild from nothing" has to mean nothing.**

    A reset that left a demo HR and four demo openings behind leaves the thing
    everybody then tests against: an account nobody signed up for and jobs
    nobody created through the API. `make seed` is still there for when that
    convenience is wanted — it is just no longer what a reset means.

    Asserted against the module rather than by running it, because running it
    drops a database. The import is the coupling: `dev_reset` cannot seed
    without reaching for `seed`.
    """
    source = Path(dev_reset.__file__).read_text()

    assert "seed_with" not in source
    assert "from app import seed" not in source
