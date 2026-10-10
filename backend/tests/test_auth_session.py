"""What a session cookie does once it exists, and what ends it.

`GET /auth/me` is the first endpoint that has a caller at all, so these are
also the tests that the cookie → `request.state.hr_user_id` → `Scope` chain
from T05 is connected at both ends.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.features.auth.resource import SESSION_COOKIE
from app.features.sessions.model import Session
from tests.database import PHRASE, api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in(client: AsyncClient) -> None:
    response = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert response.status_code == HTTPStatus.NO_CONTENT


def test_the_cookie_says_who_the_caller_is() -> None:
    """The whole chain in one request: cookie, session row, caller, response."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await _sign_in(client)

            response = await client.get("/auth/me")

            assert response.status_code == HTTPStatus.OK
            assert response.json() == {
                "name": "Demo HR",
                "email": EMAIL,
                # camelCase, like every other field this API emits.
                "companyName": "Demo Company",
                # True: signing in is refused until the address is confirmed
                # (T06.4c), so every caller `/auth/me` ever answers for is.
                "emailVerified": True,
                # Nobody is an owner unless `OWNER_EMAILS` says so (D19).
                "isOwner": False,
                "country": "IN",
                "canUseApp": True,
            }

    asyncio.run(check())


@pytest.mark.parametrize(
    "cookie", [None, "not-a-real-token"], ids=["no cookie", "a made-up cookie"]
)
def test_without_a_live_session_there_is_no_caller(cookie: str | None) -> None:
    """Both answer 401, and neither says which it was."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            if cookie is not None:
                client.cookies.set(SESSION_COOKIE, cookie)

            response = await client.get("/auth/me")

            assert response.status_code == HTTPStatus.UNAUTHORIZED
            assert response.json()["code"] == "UNAUTHENTICATED"

    asyncio.run(check())


def test_signing_out_ends_the_session_on_the_server() -> None:
    """Not just in the browser. The revoked token is replayed by hand, as
    somebody who had copied it would, and it is refused."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await _sign_in(client)
            stolen = client.cookies[SESSION_COOKIE]

            assert (await client.post("/auth/logout")).status_code == HTTPStatus.NO_CONTENT

            client.cookies.set(SESSION_COOKIE, stolen)
            assert (await client.get("/auth/me")).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_signing_out_also_takes_the_cookie_back() -> None:
    """Every attribute has to match the one that was set, or the browser keeps
    sending a token it will only be refused for."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await _sign_in(client)

            response = await client.post("/auth/logout")

            assert "path=/" in response.headers["set-cookie"].lower()
            assert SESSION_COOKIE not in client.cookies

    asyncio.run(check())


def test_signing_out_twice_or_without_a_session_is_still_fine() -> None:
    """Sign-out is not a place to tell anyone whether a token was real."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)

            assert (await client.post("/auth/logout")).status_code == HTTPStatus.NO_CONTENT

            await _sign_in(client)
            await client.post("/auth/logout")
            assert (await client.post("/auth/logout")).status_code == HTTPStatus.NO_CONTENT

    asyncio.run(check())


def test_signing_out_of_one_device_leaves_the_other_signed_in() -> None:
    """The reason sessions are rows. Revoking the laptop must not sign the
    phone out, and a shared token would do exactly that."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await _sign_in(client)
            laptop = client.cookies[SESSION_COOKIE]
            await _sign_in(client)  # signing in again is a second session
            phone = client.cookies[SESSION_COOKIE]
            assert laptop != phone

            client.cookies.set(SESSION_COOKIE, laptop)
            await client.post("/auth/logout")

            client.cookies.set(SESSION_COOKIE, phone)
            assert (await client.get("/auth/me")).status_code == HTTPStatus.OK

    asyncio.run(check())


def test_an_expired_session_stops_being_a_caller() -> None:
    """Nobody signs out of an abandoned session, so the clock has to end it."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await _sign_in(client)

            # Waiting out a fourteen-day lifetime is not a test.
            session = (await db.scalars(select(Session))).one()
            session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await db.flush()

            assert (await client.get("/auth/me")).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


@pytest.mark.parametrize(
    "cookie", [None, "not-a-real-token"], ids=["no cookie", "a made-up cookie"]
)
def test_the_session_check_answers_nobody_without_a_401(cookie: str | None) -> None:
    """What the app asks on every load, the landing page included: a visitor
    who is not signed in is a 200 with no user, not a refusal."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            if cookie is not None:
                client.cookies.set(SESSION_COOKIE, cookie)

            response = await client.get("/auth/session")

            assert response.status_code == HTTPStatus.OK
            assert response.json() == {"user": None}

    asyncio.run(check())


def test_the_session_check_names_the_signed_in_caller() -> None:
    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await _sign_in(client)

            response = await client.get("/auth/session")

            assert response.status_code == HTTPStatus.OK
            assert response.json()["user"]["email"] == EMAIL

    asyncio.run(check())
