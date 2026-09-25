"""Confirming an address with the code emailed to it (D4, revised 2026-09-25).

What is worth protecting: the code a signup sends confirms that account and
lets it sign in; it works once; a wrong code confirms nothing, and a handful
of them end it; a new code replaces the old; an address nobody has is refused
in exactly the words a wrong code is; and wrong codes count against the caller
like wrong passwords.
"""

import asyncio
from datetime import datetime
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.audit_logs.model import AuditLog
from app.features.auth.one_time_code import MAX_ATTEMPTS
from app.features.auth.rate_limit import MAX_FAILURES
from app.features.auth.service import VERIFIED
from app.features.hr_users.model import HrUser
from tests.database import PHRASE, Inbox, committing_api, prepare_test_database

EMAIL = "asha@northwind.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _register(client: AsyncClient) -> None:
    response = await client.post(
        "/auth/register", json={"name": "Asha Menon", "email": EMAIL, "password": PHRASE}
    )
    assert response.status_code == HTTPStatus.ACCEPTED


async def _verify(client: AsyncClient, code: str, email: str = EMAIL) -> Any:
    return await client.post("/auth/verify", json={"email": email, "code": code})


async def _verified_at(db: AsyncSession) -> datetime | None:
    db.expire_all()
    return (await db.scalars(select(HrUser))).one().email_verified_at


def _wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def test_the_code_a_signup_sends_confirms_that_account() -> None:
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
            trail = (await db.scalars(select(AuditLog).where(AuditLog.action == VERIFIED))).all()
            assert len(trail) == 1
            assert trail[0].ip_address is not None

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

            # The right code, too late: it is gone.
            assert (await _verify(client, right)).status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert await _verified_at(db) is None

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
