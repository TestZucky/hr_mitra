"""`python -m app.load_seed`, the load test's accounts (tools/load_test)."""

import asyncio
import sys
from pathlib import Path

import pytest

from app import load_seed, seed
from app.features.hr_users import service as hr_users
from app.features.hr_users.passwords import verify_password
from tests.database import prepare_test_database, transaction


def test_it_is_refused_outside_dev(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Never a way to put load-test accounts in prod."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["load_seed", "3"])

    with pytest.raises(SystemExit) as excinfo:
        load_seed.main()

    assert "APP_ENV is test" in str(excinfo.value)


def test_the_accounts_stay_inside_the_reserved_test_domain() -> None:
    assert load_seed.email_of(7) == "load-007@loadtest.test"


def test_it_makes_confirmed_accounts_once() -> None:
    """Confirmed, so they can sign in with no inbox; a second run adds none."""

    async def check() -> None:
        async with transaction() as db:
            assert await load_seed.seed(db, 3) == 3
            assert await load_seed.seed(db, 3) == 0

            credentials = await hr_users.credentials_for(db, load_seed.email_of(3))
            assert credentials is not None
            assert credentials.email_verified
            assert credentials.password_hash is not None
            assert verify_password(credentials.password_hash, seed.DEMO_PASSWORD)

    prepare_test_database()
    asyncio.run(check())
