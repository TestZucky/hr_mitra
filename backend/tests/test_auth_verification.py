"""Confirming an address with the code emailed to it (D4, revised 2026-09-27).

What is worth protecting: the code a signup sends makes the account, with the
password sent alongside it, and lets it sign in; it works once; a wrong code
confirms nothing, and a handful of them end it; a new code replaces the old;
an address nobody has is refused in exactly the words a wrong code is; wrong
codes count against the caller like wrong passwords; and an account made
before the change and never confirmed goes to whoever confirms it. Once
confirmed, the HR is welcomed by email, once, and a welcome the provider
refuses does not undo the account.
"""

import asyncio
from datetime import datetime
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.mailer import MailerError
from app.features.audit_logs.model import AuditLog
from app.features.auth.one_time_code import MAX_ATTEMPTS
from app.features.auth.rate_limit import MAX_FAILURES
from app.features.auth.service import SIGNED_UP, VERIFIED
from app.features.hr_users.model import HrUser
from tests.database import PHRASE, Inbox, committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _register(client: AsyncClient) -> None:
    response = await client.post(
        "/auth/register",
        json={"name": "Asha Menon", "email": EMAIL, "password": PHRASE, "country": "IN"},
    )
    assert response.status_code == HTTPStatus.ACCEPTED


async def _verify(
    client: AsyncClient, code: str, email: str = EMAIL, password: str = PHRASE
) -> Any:
    return await client.post(
        "/auth/verify",
        json={
            "email": email,
            "code": code,
            "password": password,
            "name": "Asha Menon",
            "country": "IN",
        },
    )


async def _verified_at(db: AsyncSession) -> datetime | None:
    db.expire_all()
    return (await db.scalars(select(HrUser))).one().email_verified_at


def _wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def test_the_code_a_signup_sends_makes_the_account() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _register(client)
            [code] = inbox.verification_codes

            response = await _verify(client, code)

            assert response.status_code == HTTPStatus.NO_CONTENT
            assert await _verified_at(db) is not None
            signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
            assert signed_in.status_code == HTTPStatus.NO_CONTENT
            trail = (await db.scalars(select(AuditLog).order_by(AuditLog.id))).all()
            assert [entry.action for entry in trail[:2]] == [SIGNED_UP, VERIFIED]
            assert all(entry.ip_address for entry in trail)

    asyncio.run(check())


def test_a_confirmed_address_is_welcomed_once() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            await _register(client)
            code = inbox.verification_codes[-1]

            assert (await _verify(client, code)).status_code == HTTPStatus.NO_CONTENT
            await _verify(client, code)

            [(to, name, link)] = inbox.welcomes
            assert (to, name) == (EMAIL, "Asha Menon")
            assert link.endswith("/overview")

    asyncio.run(check())


class _WelcomeRefused(Inbox):
    async def send_welcome(self, **_: str | int) -> None:
        raise MailerError("the provider refused the send with HTTP 500")


def test_a_welcome_that_does_not_go_out_leaves_the_account_made() -> None:
    async def check() -> None:
        inbox = _WelcomeRefused()
        async with committing_api(mailer=inbox) as (client, db):
            await _register(client)

            response = await _verify(client, inbox.verification_codes[-1])

            assert response.status_code == HTTPStatus.NO_CONTENT
            assert await _verified_at(db) is not None

    asyncio.run(check())


def test_a_code_works_once() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            await _register(client)
            code = inbox.verification_codes[-1]

            assert (await _verify(client, code)).status_code == HTTPStatus.NO_CONTENT
            again = await _verify(client, code)

            assert again.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert again.json()["code"] == "INVALID_CODE"

    asyncio.run(check())


def test_wrong_codes_confirm_nothing_and_enough_of_them_end_the_code() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _register(client)
            right = inbox.verification_codes[-1]

            for _ in range(MAX_ATTEMPTS):
                wrong = await _verify(client, _wrong(right))
                assert wrong.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

            # The right code, too late: it is gone, and no account was made.
            assert (await _verify(client, right)).status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            db.expire_all()
            assert (await db.scalars(select(HrUser))).first() is None

    asyncio.run(check())


def test_a_new_code_replaces_the_old_one() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _register(client)
            old = inbox.verification_codes[-1]

            resent = await client.post("/auth/resend-verification", json={"email": EMAIL})
            assert resent.status_code == HTTPStatus.ACCEPTED
            new = inbox.verification_codes[-1]

            if old != new:  # one in a million, the same six digits again
                assert (await _verify(client, old)).status_code == (HTTPStatus.UNPROCESSABLE_ENTITY)
            assert (await _verify(client, new)).status_code == HTTPStatus.NO_CONTENT
            assert await _verified_at(db) is not None

    asyncio.run(check())


def test_an_address_nobody_has_is_refused_in_the_same_words() -> None:
    """Otherwise this endpoint is a way to ask who has an account here."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            await _register(client)
            wrong = await _verify(client, _wrong(inbox.verification_codes[-1]))
            nobody = await _verify(client, "123456", email="nobody@nowhere.test")

            assert nobody.status_code == wrong.status_code
            assert nobody.json()["code"] == wrong.json()["code"]
            assert nobody.json()["detail"] == wrong.json()["detail"]

    asyncio.run(check())


def test_guessing_codes_is_limited_like_guessing_passwords() -> None:
    async def check() -> None:
        async with committing_api(mailer=Inbox()) as (client, _):
            for _ in range(MAX_FAILURES):
                await _verify(client, "000000", email="nobody@nowhere.test")

            limited = await _verify(client, "000000", email="nobody@nowhere.test")

            assert limited.status_code == HTTPStatus.TOO_MANY_REQUESTS

    asyncio.run(check())


def test_a_weak_password_is_refused_without_spending_the_code() -> None:
    """Checked before the code is: a typo in the password should not cost the
    person their code."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            await _register(client)
            code = inbox.verification_codes[-1]

            # Not spelled inline: ruff reads a literal there as a credential.
            too_short = "short"
            weak = await _verify(client, code, password=too_short)
            assert weak.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert weak.json()["errors"][0]["field"] == "password"

            assert (await _verify(client, code)).status_code == HTTPStatus.NO_CONTENT

    asyncio.run(check())


def test_an_old_unconfirmed_account_goes_to_whoever_confirms_it() -> None:
    """Accounts made before 2026-09-27 were created at signup, with whatever
    password was typed, and some were never confirmed. Confirming one proves
    who reads the address, so it takes the password sent with the code, and
    the one it was made with stops working."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            claimed = PHRASE[::-1] + "Z"
            await register_hr(db, EMAIL, claimed, verified=False)
            await db.commit()

            resent = await client.post("/auth/resend-verification", json={"email": EMAIL})
            assert resent.status_code == HTTPStatus.ACCEPTED
            assert (await _verify(client, inbox.verification_codes[-1])).status_code == (
                HTTPStatus.NO_CONTENT
            )

            owner = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
            other = await client.post("/auth/login", json={"email": EMAIL, "password": claimed})
            assert owner.status_code == HTTPStatus.NO_CONTENT
            assert other.status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())
