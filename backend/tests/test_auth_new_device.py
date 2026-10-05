"""A right password on a browser not remembered takes an emailed code too
(2026-10-05, `app/features/auth/trusted_device.py`).

What is worth protecting: a password alone opens no session on a new browser;
"Remember this device" makes the next sign-in there password-only, and only
for that account; not ticking it remembers nothing; an owner is asked every
time however the browser was remembered; and a password change forgets every
remembered browser.
"""

import asyncio
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient

from app.features.auth.resource import DEVICE_COOKIE, SESSION_COOKIE
from tests.database import PHRASE, Inbox, api, prepare_test_database, register_hr

HR = "asha@northwind.test"
OTHER_HR = "ravi@northwind.test"
OWNER = "owner@hrmitra.test"
NEW_PHRASE = PHRASE[::-1] + "Z"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _password(client: AsyncClient, email: str = HR, password: str = PHRASE) -> Any:
    return await client.post("/auth/login", json={"email": email, "password": password})


async def _code(client: AsyncClient, started: Any, inbox: Inbox, *, remember: bool) -> Any:
    return await client.post(
        "/auth/login/code",
        json={
            "challengeId": started.json()["challengeId"],
            "code": inbox.sign_in_codes[-1],
            "remember": remember,
        },
    )


async def _sign_out(client: AsyncClient) -> None:
    assert (await client.post("/auth/logout")).status_code == HTTPStatus.NO_CONTENT


def test_a_new_browser_needs_the_code_and_a_remembered_one_does_not() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, new_device_code=True) as (client, db):
            await register_hr(db, HR, PHRASE)

            started = await _password(client)

            assert started.status_code == HTTPStatus.ACCEPTED
            assert started.json()["canRemember"] is True
            assert SESSION_COOKIE not in started.cookies
            assert (await client.get("/auth/me")).status_code == HTTPStatus.UNAUTHORIZED

            finished = await _code(client, started, inbox, remember=True)

            assert finished.status_code == HTTPStatus.NO_CONTENT
            assert DEVICE_COOKIE in finished.cookies
            await _sign_out(client)

            again = await _password(client)

            assert again.status_code == HTTPStatus.NO_CONTENT
            assert len(inbox.sign_in_codes) == 1

    asyncio.run(check())


def test_not_ticking_remember_asks_again_next_time() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, new_device_code=True) as (client, db):
            await register_hr(db, HR, PHRASE)
            finished = await _code(client, await _password(client), inbox, remember=False)
            assert finished.status_code == HTTPStatus.NO_CONTENT
            assert DEVICE_COOKIE not in finished.cookies
            await _sign_out(client)

            assert (await _password(client)).status_code == HTTPStatus.ACCEPTED

    asyncio.run(check())


def test_a_browser_remembered_for_one_hr_is_new_to_another() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, new_device_code=True) as (client, db):
            await register_hr(db, HR, PHRASE)
            await register_hr(db, OTHER_HR, PHRASE)
            await _code(client, await _password(client), inbox, remember=True)
            await _sign_out(client)

            assert (await _password(client, OTHER_HR)).status_code == HTTPStatus.ACCEPTED

    asyncio.run(check())


def test_an_owner_is_asked_every_time() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(owner_emails=frozenset({OWNER}), mailer=inbox, new_device_code=True) as (
            client,
            db,
        ):
            await register_hr(db, OWNER, PHRASE)
            started = await _password(client, OWNER)
            assert started.json()["canRemember"] is False
            await _code(client, started, inbox, remember=True)
            await _sign_out(client)

            assert (await _password(client, OWNER)).status_code == HTTPStatus.ACCEPTED

    asyncio.run(check())


def test_a_password_change_forgets_every_remembered_browser() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, new_device_code=True) as (client, db):
            await register_hr(db, HR, PHRASE)
            await _code(client, await _password(client), inbox, remember=True)

            changed = await client.post(
                "/auth/password", json={"currentPassword": PHRASE, "newPassword": NEW_PHRASE}
            )
            assert changed.status_code == HTTPStatus.NO_CONTENT
            await _sign_out(client)

            assert (await _password(client, password=NEW_PHRASE)).status_code == (
                HTTPStatus.ACCEPTED
            )

    asyncio.run(check())


def test_switched_off_a_password_is_enough() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, new_device_code=False) as (client, db):
            await register_hr(db, HR, PHRASE)

            assert (await _password(client)).status_code == HTTPStatus.NO_CONTENT
            assert inbox.sign_in_codes == []

    asyncio.run(check())
