"""Login rate limiting, end to end against the real app and a real Redis.

What this protects is the endpoint everything else hangs off. Without it a
login form is an open invitation to work through a password list, and, because
Argon2 costs about 35 ms a guess, a way to buy the server's CPU by the
request.
"""

import asyncio
from http import HTTPStatus

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.auth.rate_limit import MAX_FAILURES
from app.features.auth.resource import SESSION_COOKIE
from app.features.sessions.model import Session
from tests.database import PHRASE, api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _login(client: AsyncClient, password: str, email: str = EMAIL) -> Response:
    return await client.post("/auth/login", json={"email": email, "password": password})


async def _sessions(db: AsyncSession) -> int:
    return (await db.scalars(select(func.count()).select_from(Session))).one()


def test_enough_wrong_passwords_from_one_address_stop_being_answered() -> None:
    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)

            for _ in range(MAX_FAILURES):
                assert (await _login(client, "wrong")).status_code == HTTPStatus.UNAUTHORIZED

            refused = await _login(client, "wrong")

            assert refused.status_code == HTTPStatus.TOO_MANY_REQUESTS
            assert refused.json()["code"] == "TOO_MANY_REQUESTS"
            # Without this a client has no way to behave, so it retries harder.
            assert int(refused.headers["retry-after"]) > 0

    asyncio.run(check())


def test_the_last_attempt_inside_the_allowance_still_works() -> None:
    """The boundary, in the direction that matters: an office that has sent
    nine wrong passwords must still be able to get in on the tenth. The nine
    are for another account, since five at one account from one address is
    that account's lockout (`test_auth_lockout.py`)."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            for _ in range(MAX_FAILURES - 1):
                await _login(client, "wrong", "someone.else@northwind.test")

            response = await _login(client, PHRASE)

            assert response.status_code == HTTPStatus.NO_CONTENT
            assert client.cookies[SESSION_COOKIE]

    asyncio.run(check())


def test_a_blocked_address_is_refused_even_with_the_right_password() -> None:
    """The point of checking before the password: a blocked address costs no
    Argon2, so flooding the endpoint cannot be turned into a CPU bill."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            for _ in range(MAX_FAILURES):
                await _login(client, "wrong")

            response = await _login(client, PHRASE)

            assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS
            assert await _sessions(db) == 0
            assert SESSION_COOKIE not in client.cookies

    asyncio.run(check())


def test_signing_in_correctly_never_spends_the_allowance() -> None:
    """Failures only. An office behind one address must not be able to lock
    itself out by working normally, which is what lets the allowance be small."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)

            for _ in range(MAX_FAILURES * 2):
                assert (await _login(client, PHRASE)).status_code == HTTPStatus.NO_CONTENT

            assert (await _login(client, "wrong")).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())
