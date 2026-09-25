"""An owner's sign-in takes an emailed code as well as the password (T41a, D22).

What is worth protecting: an owner's right password opens **no session** until
the code comes back; the code works once; a handful of wrong codes kills the
challenge; a code that could not be sent leaves nothing to guess at; and an HR
who is not an owner signs in exactly as before.
"""

import asyncio
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.features.audit_logs.model import AuditLog
from app.features.auth.mailer import MailerError
from app.features.auth.resource import SESSION_COOKIE
from app.features.auth.service import SIGN_IN_CODE_FAILED, SIGN_IN_CODE_SENT, SIGNED_IN
from app.features.auth.sign_in_code import MAX_ATTEMPTS
from tests.database import PHRASE, Inbox, api, prepare_test_database, register_hr

OWNER = "owner@hrmitra.test"
HR = "asha@northwind.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _password(client: AsyncClient, email: str = OWNER) -> Any:
    return await client.post("/auth/login", json={"email": email, "password": PHRASE})


async def _code(client: AsyncClient, challenge_id: str, code: str) -> Any:
    return await client.post("/auth/login/code", json={"challengeId": challenge_id, "code": code})


def _wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def test_an_owner_is_signed_in_only_once_the_code_comes_back() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(owner_emails=frozenset({OWNER}), mailer=inbox) as (client, db):
            await register_hr(db, OWNER, PHRASE)

            started = await _password(client)

            assert started.status_code == HTTPStatus.ACCEPTED
            assert SESSION_COOKIE not in started.cookies
            assert (await client.get("/auth/me")).status_code == HTTPStatus.UNAUTHORIZED
            [code] = inbox.sign_in_codes
            assert len(code) == 6 and code.isdigit()

            finished = await _code(client, started.json()["challengeId"], code)

            assert finished.status_code == HTTPStatus.NO_CONTENT
            me = await client.get("/auth/me")
            assert me.json()["isOwner"] is True
            actions = (await db.scalars(select(AuditLog.action).order_by(AuditLog.id))).all()
            assert actions[-2:] == [SIGN_IN_CODE_SENT, SIGNED_IN]

    asyncio.run(check())


def test_an_hr_who_is_not_an_owner_signs_in_as_before() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(owner_emails=frozenset({OWNER}), mailer=inbox) as (client, db):
            await register_hr(db, HR, PHRASE)

            response = await _password(client, HR)

            assert response.status_code == HTTPStatus.NO_CONTENT
            assert inbox.sign_in_codes == []

    asyncio.run(check())


def test_a_code_opens_one_session_and_only_once() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(owner_emails=frozenset({OWNER}), mailer=inbox) as (client, db):
            await register_hr(db, OWNER, PHRASE)
            challenge_id = (await _password(client)).json()["challengeId"]

            first = await _code(client, challenge_id, inbox.sign_in_codes[-1])
            again = await _code(client, challenge_id, inbox.sign_in_codes[-1])

            assert first.status_code == HTTPStatus.NO_CONTENT
            assert again.status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_wrong_codes_are_refused_and_enough_of_them_end_the_challenge() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(owner_emails=frozenset({OWNER}), mailer=inbox) as (client, db):
            await register_hr(db, OWNER, PHRASE)
            challenge_id = (await _password(client)).json()["challengeId"]
            right = inbox.sign_in_codes[-1]

            for _ in range(MAX_ATTEMPTS):
                wrong = await _code(client, challenge_id, _wrong(right))
                assert wrong.status_code == HTTPStatus.UNAUTHORIZED

            # The right code, too late: the challenge is gone.
            assert (await _code(client, challenge_id, right)).status_code == (
                HTTPStatus.UNAUTHORIZED
            )
            failed = (
                await db.scalars(select(AuditLog).where(AuditLog.action == SIGN_IN_CODE_FAILED))
            ).all()
            assert len(failed) == MAX_ATTEMPTS + 1
            assert all(row.hr_user_id is not None for row in failed[:MAX_ATTEMPTS])

    asyncio.run(check())


def test_a_code_that_could_not_be_sent_leaves_nothing_to_answer() -> None:
    class Broken(Inbox):
        async def send_sign_in_code(self, *, email: str, code: str, minutes: int) -> None:
            self.sign_in_codes.append(code)
            raise MailerError("the provider is down")

    async def check() -> None:
        inbox = Broken()
        async with api(owner_emails=frozenset({OWNER}), mailer=inbox) as (client, db):
            await register_hr(db, OWNER, PHRASE)

            response = await _password(client)

            assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
            assert SESSION_COOKIE not in response.cookies

    asyncio.run(check())
