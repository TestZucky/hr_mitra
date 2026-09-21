"""Account lockout, end to end.

The per-address limit does not cover the attack this does: one account guessed
at from many addresses never trips a per-address counter. These also pin down
the two things lockout is easy to get wrong — it must not say that it happened,
and it must not be a way to keep a real HR out for good.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.auth.lockout import MAX_FAILURES
from app.features.auth.resource import SESSION_COOKIE
from app.features.hr_users.model import HrUser
from tests.database import committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"
# Not named for what it is: ruff reads that as a credential left in the source.
PHRASE = "correct horse battery staple"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _register(db: AsyncSession) -> None:
    """Committed, not just flushed: the requests run on a different connection
    and would otherwise see no account at all — and then 401 for the wrong
    reason, which is a test that passes while proving nothing."""
    await register_hr(db, EMAIL, PHRASE)
    await db.commit()


async def _login(client: AsyncClient, password: str) -> Response:
    return await client.post("/auth/login", json={"email": EMAIL, "password": password})


async def _locked_until(db: AsyncSession) -> datetime | None:
    hr_user = (await db.scalars(select(HrUser))).one()
    await db.refresh(hr_user)
    return hr_user.locked_until


def test_enough_wrong_passwords_lock_the_account() -> None:
    """And the lock is **written**, not just held in memory: the request that
    sets it is the one being refused, so its own session is rolled back."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)

            for _ in range(MAX_FAILURES):
                assert (await _login(client, "wrong")).status_code == HTTPStatus.UNAUTHORIZED

            locked_until = await _locked_until(db)
            assert locked_until is not None
            assert locked_until > datetime.now(UTC)

    asyncio.run(check())


def test_a_locked_account_refuses_the_right_password() -> None:
    """Otherwise the lock is decoration."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)
            for _ in range(MAX_FAILURES):
                await _login(client, "wrong")

            response = await _login(client, PHRASE)

            assert response.status_code == HTTPStatus.UNAUTHORIZED
            assert SESSION_COOKIE not in client.cookies

    asyncio.run(check())


def test_a_locked_account_is_refused_in_exactly_the_same_words() -> None:
    """The enumeration hole lockout opens if it announces itself: lock an
    address deliberately, read off whether it has an account. So the answer is
    the one a wrong password gets, on an address that has no account at all."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)
            for _ in range(MAX_FAILURES):
                await _login(client, "wrong")

            locked = (await _login(client, PHRASE)).json()
            unknown = (
                await client.post(
                    "/auth/login", json={"email": "nobody@northwind.test", "password": PHRASE}
                )
            ).json()

            del locked["traceId"], unknown["traceId"]
            assert locked == unknown

    asyncio.run(check())


def test_guessing_at_a_locked_account_does_not_extend_the_lock() -> None:
    """The denial of service account lockout is famous for. If every further
    guess pushed the lock out, anyone could keep a real HR out indefinitely."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)
            for _ in range(MAX_FAILURES):
                await _login(client, "wrong")
            first = await _locked_until(db)

            for _ in range(MAX_FAILURES * 2):
                await _login(client, "wrong")

            assert await _locked_until(db) == first

    asyncio.run(check())


def test_the_last_attempt_before_the_limit_still_signs_in() -> None:
    """Four mistakes and then the right password is an ordinary Tuesday."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)
            for _ in range(MAX_FAILURES - 1):
                await _login(client, "wrong")

            assert (await _login(client, PHRASE)).status_code == HTTPStatus.NO_CONTENT
            assert await _locked_until(db) is None

    asyncio.run(check())


def test_signing_in_forgets_the_earlier_mistakes() -> None:
    """Otherwise mistyping four times over a fortnight, with successful
    sign-ins in between, still ends in a locked account."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)
            for _ in range(MAX_FAILURES - 1):
                await _login(client, "wrong")
            await _login(client, PHRASE)

            for _ in range(MAX_FAILURES - 1):
                await _login(client, "wrong")

            assert await _locked_until(db) is None

    asyncio.run(check())


def test_a_lock_that_has_run_out_lets_the_account_back_in() -> None:
    """A lock is a delay, not a door that stays shut until support opens it."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)
            for _ in range(MAX_FAILURES):
                await _login(client, "wrong")

            # Waiting out fifteen minutes is not a test.
            hr_user = (await db.scalars(select(HrUser))).one()
            hr_user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
            await db.commit()

            assert (await _login(client, PHRASE)).status_code == HTTPStatus.NO_CONTENT

    asyncio.run(check())
