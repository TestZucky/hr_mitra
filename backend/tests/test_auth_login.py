"""`POST /auth/login` end to end: the real app, the real database.

These are contract tests, they go through routing, validation, the middleware
and the error handlers, because that is where a login actually lives. What they
protect is the part of the product that is attacked first.
"""

import asyncio
import time
from http import HTTPStatus

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.auth.resource import MAX_PASSWORD_LENGTH, SESSION_COOKIE
from app.features.hr_users.passwords import hash_password, verify_password
from app.features.sessions.model import Session
from tests.database import PHRASE, api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sessions(db: AsyncSession) -> int:
    return (await db.scalars(select(func.count()).select_from(Session))).one()


async def _login(client: AsyncClient, email: str, password: str) -> Response:
    return await client.post("/auth/login", json={"email": email, "password": password})


def test_a_correct_password_opens_a_session() -> None:
    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)

            response = await _login(client, EMAIL, PHRASE)

            assert response.status_code == HTTPStatus.NO_CONTENT
            assert await _sessions(db) == 1
            # The cookie is the whole result of the call.
            assert client.cookies[SESSION_COOKIE]

    asyncio.run(check())


def test_the_cookie_is_httponly_secure_and_samesite() -> None:
    """Three flags, three different attacks: script theft, plain HTTP, and
    another site spending the session on the HR's behalf."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)

            response = await _login(client, EMAIL, PHRASE)

            cookie = response.headers["set-cookie"]
            assert "HttpOnly" in cookie
            assert "Secure" in cookie
            assert "SameSite=lax" in cookie
            assert "Path=/" in cookie

    asyncio.run(check())


def test_what_the_browser_holds_is_not_what_the_database_holds() -> None:
    """The token travels; only its hash is stored. A copy of this table is of
    no use to whoever takes it."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await _login(client, EMAIL, PHRASE)

            stored = (await db.scalars(select(Session))).one()
            assert client.cookies[SESSION_COOKIE].encode() != stored.token_hash

    asyncio.run(check())


def test_a_wrong_password_is_refused_and_opens_nothing() -> None:
    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)

            response = await _login(client, EMAIL, "not the password")

            assert response.status_code == HTTPStatus.UNAUTHORIZED
            assert response.json()["code"] == "UNAUTHENTICATED"
            assert SESSION_COOKIE not in client.cookies
            assert await _sessions(db) == 0

    asyncio.run(check())


def test_an_unknown_address_is_told_there_is_no_account() -> None:
    """Said plainly (decided 2026-09-28), so a typo is caught at once rather
    than read as a wrong password."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)

            wrong_password = await _login(client, EMAIL, "not the password")
            unknown_address = await _login(client, "nobody@northwind.test", PHRASE)

            assert wrong_password.status_code == unknown_address.status_code == 401
            assert wrong_password.json()["detail"] == "Email or password is incorrect."
            assert unknown_address.json()["code"] == "NO_ACCOUNT"
            assert unknown_address.json()["detail"] == "No account with this email."

    asyncio.run(check())


def test_an_unknown_address_costs_the_same_work_as_a_wrong_password() -> None:
    """The timing half of the same rule.

    Asserted as a floor against one real Argon2 verify rather than by comparing
    the two requests to each other: the difference this is looking for is
    ~100ms against ~1ms, and a floor says "the hashing happened" without
    turning scheduler noise into a failing build.

    **The hash is made before the clock starts.** Timing it as well measured
    roughly two and a half verifies and then halved that, so the floor sat
    *above* the work a login actually does, the test passed on the request's
    own overhead making up the difference, and failed whenever that overhead
    dipped. That is the flake T27.1 went looking for, and it was in the
    measurement rather than in the rule.
    """

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)

            stored = hash_password(PHRASE)
            reference = time.perf_counter()
            verify_password(stored, "not the password")
            one_verify = time.perf_counter() - reference

            started = time.perf_counter()
            await _login(client, "nobody@northwind.test", PHRASE)
            unknown_address = time.perf_counter() - started

            assert unknown_address >= one_verify / 2

    asyncio.run(check())


def test_an_account_with_no_password_cannot_sign_in() -> None:
    """An HR who has only ever used an identity provider (D4). There is no hash
    to match, which must read as a wrong password, not as an error."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL)  # no password

            response = await _login(client, EMAIL, PHRASE)

            assert response.status_code == HTTPStatus.UNAUTHORIZED
            assert await _sessions(db) == 0

    asyncio.run(check())


@pytest.mark.parametrize(
    "body",
    [
        {"email": EMAIL},
        {"password": PHRASE},
        {"email": EMAIL, "password": PHRASE, "rememberMe": True},
        {"email": "", "password": PHRASE},
    ],
    ids=["no password", "no email", "unknown field", "empty email"],
)
def test_a_malformed_request_is_rejected_before_anything_is_checked(
    body: dict[str, object],
) -> None:
    """Including the unknown field: one that is silently ignored is one a
    client believes in. Nothing here should reach the database."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)

            response = await client.post("/auth/login", json=body)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert response.json()["errors"]
            assert await _sessions(db) == 0

    asyncio.run(check())


def test_an_enormous_password_is_rejected_rather_than_hashed() -> None:
    """Argon2 has no length limit of its own, so without the cap this endpoint
    is a way to buy CPU time with one request."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)

            response = await _login(client, EMAIL, "x" * (MAX_PASSWORD_LENGTH + 1))

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())
