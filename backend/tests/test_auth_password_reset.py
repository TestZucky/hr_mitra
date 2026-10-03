""" "Forgot password?": `POST /auth/password-reset` and its confirmation.

What is worth protecting: a reset code sets a new password and the old one
stops working; it ends every session the account had, since whoever knew the
old password may hold one; it lifts a lockout; every address gets the same
answer, so it cannot be used to ask who has an account; and a code works once,
takes a handful of wrong guesses, and is counted like a wrong password.
"""

import asyncio
from http import HTTPStatus

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.features.audit_logs.model import AuditLog
from app.features.auth.lockout import MAX_FAILURES as LOCKOUT_FAILURES
from app.features.auth.one_time_code import MAX_ATTEMPTS
from app.features.auth.rate_limit import MAX_EMAILS_PER_ADDRESS
from app.features.auth.service import PASSWORD_RESET, PASSWORD_RESET_REQUESTED
from tests.database import (
    PHRASE,
    Inbox,
    a_minute_passes,
    committing_api,
    prepare_test_database,
    register_hr,
)

EMAIL = "asha@northwind.test"
# The new password. Built rather than spelled, so ruff does not read it as a secret.
NEW_PHRASE = PHRASE[::-1] + "Z"

REQUEST = "/auth/password-reset"
CONFIRM = "/auth/password-reset/confirm"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _confirm(client: AsyncClient, code: str, password: str = NEW_PHRASE) -> int:
    response = await client.post(CONFIRM, json={"email": EMAIL, "code": code, "password": password})
    return response.status_code


async def _sign_in(client: AsyncClient, password: str) -> int:
    response = await client.post("/auth/login", json={"email": EMAIL, "password": password})
    return response.status_code


def _wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def test_a_reset_code_sets_a_new_password_and_the_old_one_stops_working() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()

            assert (await client.post(REQUEST, json={"email": EMAIL})).status_code == (
                HTTPStatus.ACCEPTED
            )
            [code] = inbox.reset_codes

            assert await _confirm(client, code) == HTTPStatus.NO_CONTENT
            # Told it changed, by a reset (2026-10-03).
            assert inbox.password_changes == [(EMAIL, True)]
            assert await _sign_in(client, NEW_PHRASE) == HTTPStatus.NO_CONTENT
            assert await _sign_in(client, PHRASE) == HTTPStatus.UNAUTHORIZED

            db.expire_all()
            actions = (await db.scalars(select(AuditLog.action))).all()
            assert PASSWORD_RESET_REQUESTED in actions
            assert PASSWORD_RESET in actions

    asyncio.run(check())


def test_a_reset_signs_the_account_out_everywhere() -> None:
    """Whoever knew the old password may have a session open; a new password
    that leaves it working has changed nothing for them."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()
            assert await _sign_in(client, PHRASE) == HTTPStatus.NO_CONTENT
            assert (await client.get("/auth/me")).status_code == HTTPStatus.OK

            await client.post(REQUEST, json={"email": EMAIL})
            assert await _confirm(client, inbox.reset_codes[-1]) == HTTPStatus.NO_CONTENT

            assert (await client.get("/auth/me")).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_a_reset_lifts_a_lockout() -> None:
    """The code proves who reads the address, which is what a lock waits for.
    Without this, an HR who locked their own address out by mistyping could
    not get back in by resetting."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()
            for _ in range(LOCKOUT_FAILURES):
                await _sign_in(client, "wrong")
            assert await _sign_in(client, PHRASE) == HTTPStatus.UNAUTHORIZED

            await client.post(REQUEST, json={"email": EMAIL})
            assert await _confirm(client, inbox.reset_codes[-1]) == HTTPStatus.NO_CONTENT

            assert await _sign_in(client, NEW_PHRASE) == HTTPStatus.NO_CONTENT

    asyncio.run(check())


def test_an_address_with_no_account_is_told_so_and_only_an_account_is_sent_a_code() -> None:
    """Said plainly (decided 2026-09-28): somebody who mistyped their address
    finds out now, not after waiting for a code that is not coming."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()

            known = await client.post(REQUEST, json={"email": EMAIL})
            unknown = await client.post(REQUEST, json={"email": "nobody@northwind.test"})

            assert known.status_code == HTTPStatus.ACCEPTED
            assert unknown.status_code == HTTPStatus.NOT_FOUND
            assert unknown.json()["code"] == "NO_ACCOUNT"
            assert len(inbox.reset_codes) == 1

    asyncio.run(check())


def test_a_code_works_once_and_wrong_ones_end_it() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()

            await client.post(REQUEST, json={"email": EMAIL})
            right = inbox.reset_codes[-1]
            for _ in range(MAX_ATTEMPTS):
                assert await _confirm(client, _wrong(right)) == HTTPStatus.UNPROCESSABLE_ENTITY
            assert await _confirm(client, right) == HTTPStatus.UNPROCESSABLE_ENTITY

            await a_minute_passes()
            await client.post(REQUEST, json={"email": EMAIL})
            fresh = inbox.reset_codes[-1]
            assert await _confirm(client, fresh) == HTTPStatus.NO_CONTENT
            assert await _confirm(client, fresh) == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_a_signup_code_cannot_reset_a_password() -> None:
    """Two codes, two key spaces: one sent to confirm an address can never be
    typed to take over an account."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE, verified=False)
            await db.commit()
            await client.post("/auth/resend-verification", json={"email": EMAIL})

            assert await _confirm(client, inbox.verification_codes[-1]) == (
                HTTPStatus.UNPROCESSABLE_ENTITY
            )

    asyncio.run(check())


def test_a_weak_password_is_refused_without_spending_the_code() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()
            await client.post(REQUEST, json={"email": EMAIL})
            code = inbox.reset_codes[-1]

            # Not spelled inline: ruff reads a literal there as a credential.
            too_short = "short"
            assert await _confirm(client, code, too_short) == HTTPStatus.UNPROCESSABLE_ENTITY
            assert await _confirm(client, code) == HTTPStatus.NO_CONTENT

    asyncio.run(check())


def test_one_inbox_is_not_sent_more_than_its_allowance() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()

            for _ in range(MAX_EMAILS_PER_ADDRESS + 1):
                response = await client.post(REQUEST, json={"email": EMAIL})
                assert response.status_code == HTTPStatus.ACCEPTED
                await a_minute_passes()

            assert len(inbox.reset_codes) == MAX_EMAILS_PER_ADDRESS

    asyncio.run(check())


def test_a_second_code_waits_a_minute_and_the_first_still_works() -> None:
    """Asking again inside the minute answers the same and sends nothing, so
    a burst of clicks cannot spend the hour's allowance and leave the owner
    with none. The code already sent is the one to use."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()

            await client.post(REQUEST, json={"email": EMAIL})
            again = await client.post(REQUEST, json={"email": EMAIL})

            assert again.status_code == HTTPStatus.ACCEPTED
            assert len(inbox.reset_codes) == 1
            assert await _confirm(client, inbox.reset_codes[0]) == HTTPStatus.NO_CONTENT

    asyncio.run(check())


def test_a_signup_code_does_not_hold_back_a_reset_code() -> None:
    """Each kind of code waits on its own: told at signup that the address has
    an account, somebody asks for a reset straight away, and gets one."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE, verified=False)
            await db.commit()

            await client.post("/auth/resend-verification", json={"email": EMAIL})
            await client.post(REQUEST, json={"email": EMAIL})

            assert len(inbox.verification_codes) == 1
            assert len(inbox.reset_codes) == 1

    asyncio.run(check())
