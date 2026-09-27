"""`POST /auth/password`: a signed-in HR changing their own password.

What is worth protecting: the current password is required, so a session left
open on somebody else's screen is not enough to take the account; the new one
works and the old one stops; every other session is ended while this one stays;
and the new password has to meet the same rules as at signup.
"""

import asyncio
from http import HTTPStatus

import pytest
from httpx import AsyncClient

from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"
NEW_PHRASE = PHRASE[::-1] + "Z"

CHANGE = "/auth/password"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in(client: AsyncClient, password: str = PHRASE) -> int:
    response = await client.post("/auth/login", json={"email": EMAIL, "password": password})
    return response.status_code


def test_the_new_password_works_and_the_old_one_stops() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()
            await _sign_in(client)

            changed = await client.post(
                CHANGE, json={"currentPassword": PHRASE, "newPassword": NEW_PHRASE}
            )

            assert changed.status_code == HTTPStatus.NO_CONTENT
            assert await _sign_in(client, NEW_PHRASE) == HTTPStatus.NO_CONTENT
            assert await _sign_in(client, PHRASE) == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_the_current_password_is_required() -> None:
    """A session left open is not enough to take the account."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()
            await _sign_in(client)

            refused = await client.post(
                CHANGE, json={"currentPassword": NEW_PHRASE, "newPassword": NEW_PHRASE}
            )

            assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert refused.json()["errors"][0]["field"] == "currentPassword"
            assert await _sign_in(client) == HTTPStatus.NO_CONTENT

    asyncio.run(check())


def test_every_other_session_ends_and_this_one_stays() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()
            # A second device: the same app, its own cookie jar.
            other = AsyncClient(transport=client._transport, base_url="https://testserver")
            async with other:
                await _sign_in(other)
                await _sign_in(client)

                await client.post(
                    CHANGE, json={"currentPassword": PHRASE, "newPassword": NEW_PHRASE}
                )

                assert (await client.get("/auth/me")).status_code == HTTPStatus.OK
                assert (await other.get("/auth/me")).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_the_new_password_meets_the_rules() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()
            await _sign_in(client)

            # Not spelled inline: ruff reads a literal there as a credential.
            too_short = "short"
            weak = await client.post(
                CHANGE, json={"currentPassword": PHRASE, "newPassword": too_short}
            )

            assert weak.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert weak.json()["errors"][0]["field"] == "newPassword"

    asyncio.run(check())


def test_signed_out_nobody_can_change_a_password() -> None:
    async def check() -> None:
        async with committing_api() as (client, _):
            response = await client.post(
                CHANGE, json={"currentPassword": PHRASE, "newPassword": NEW_PHRASE}
            )

            assert response.status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())
