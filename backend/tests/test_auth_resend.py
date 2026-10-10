"""`POST /auth/resend-verification`: "Send a new code".

**One answer for every address.** A signup waiting on its code, an account made
before 2026-09-27 and never confirmed, a confirmed account, and an address
nobody has used all answer 202 with no body, because telling them apart would
say who has an account here. Only the first two are sent anything.

The other questions are the same either way: does a code actually go out, is
nothing sent when it would achieve nothing, and can it be used to send somebody
a message every few seconds.
"""

import asyncio
import json
from http import HTTPStatus

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logs import configure_logging
from app.core.mailer import MailerError
from app.features.audit_logs.model import AuditLog
from app.features.auth.rate_limit import MAX_ANONYMOUS_RESENDS, MAX_EMAILS_PER_ADDRESS
from app.features.auth.service import VERIFICATION_RESENT
from tests.conftest import capture_logs, log_lines
from tests.database import (
    PHRASE,
    Inbox,
    a_minute_passes,
    committing_api,
    prepare_test_database,
    register_hr,
)

EMAIL = "asha@northwind.test"

RESEND = "/auth/resend-verification"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _signup_waiting(client: AsyncClient) -> None:
    """A signup whose code has not come back yet: no account exists."""
    response = await client.post(
        "/auth/register",
        json={"name": "Asha Menon", "email": EMAIL, "password": PHRASE, "country": "IN"},
    )
    assert response.status_code == HTTPStatus.ACCEPTED


async def _account(db: AsyncSession, *, verified: bool) -> None:
    """One HR, confirmed or not. An unconfirmed one can only be an account
    made before 2026-09-27, when signing up created it."""
    await register_hr(db, EMAIL, PHRASE, verified=verified)
    await db.commit()


async def _sign_in(client: AsyncClient, db: AsyncSession) -> None:
    await _account(db, verified=True)
    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


def test_a_waiting_signup_gets_a_new_code() -> None:
    """The whole point: the code ran out, or never arrived."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            await _signup_waiting(client)
            await a_minute_passes()

            response = await client.post(RESEND, json={"email": EMAIL})

            assert response.status_code == HTTPStatus.ACCEPTED
            assert len(inbox.verification_codes) == 2

    asyncio.run(check())


def test_an_old_unconfirmed_account_gets_a_new_code() -> None:
    """Somebody refused a sign-in for an unconfirmed address has no session,
    and the address they typed is all they have."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _account(db, verified=False)

            assert (await client.post(RESEND, json={"email": EMAIL})).status_code == (
                HTTPStatus.ACCEPTED
            )
            assert len(inbox.verification_codes) == 1

    asyncio.run(check())


def test_every_address_answers_the_same_and_only_the_waiting_ones_are_sent_a_code() -> None:
    """The enumeration leak this endpoint must not have. Saying "no such
    account" here would tell anybody who has one, and for a hiring product
    that is telling them who is hiring."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, "taken@northwind.test", PHRASE, verified=True)
            await db.commit()
            await _signup_waiting(client)
            sent_at_signup = len(inbox.verification_codes)
            await a_minute_passes()

            waiting = await client.post(RESEND, json={"email": EMAIL})
            taken = await client.post(RESEND, json={"email": "taken@northwind.test"})
            nobody = await client.post(RESEND, json={"email": "nobody@northwind.test"})

            for response in (waiting, taken, nobody):
                assert response.status_code == HTTPStatus.ACCEPTED
                assert response.content == b""
            assert len(inbox.verification_codes) == sent_at_signup + 1

    asyncio.run(check())


def test_a_signed_in_caller_is_told_nothing_different_and_sent_nothing() -> None:
    """Everybody signed in is confirmed, so a code would achieve nothing. Same
    202, so the contract has one answer."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _sign_in(client, db)

            assert (await client.post(RESEND)).status_code == HTTPStatus.ACCEPTED
            assert inbox.verification_codes == []

    asyncio.run(check())


def test_a_caller_with_neither_session_nor_address_is_told_nothing_different() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            assert (await client.post(RESEND)).status_code == HTTPStatus.ACCEPTED
            assert inbox.verification_codes == []

    asyncio.run(check())


def test_the_resend_is_recorded() -> None:
    """Against the account when there is one; a waiting signup has none yet."""

    async def check() -> None:
        async with committing_api(mailer=Inbox()) as (client, db):
            await _account(db, verified=False)

            await client.post(RESEND, json={"email": EMAIL})

            db.expire_all()
            entry = (
                await db.scalars(select(AuditLog).where(AuditLog.action == VERIFICATION_RESENT))
            ).one()
            assert entry.hr_user_id is not None
            assert entry.ip_address

    asyncio.run(check())


def test_a_caller_with_no_session_is_limited_on_themselves() -> None:
    """Counted on the caller, across addresses: counting only per address
    would let one caller work through a list."""

    async def check() -> None:
        async with committing_api(mailer=Inbox()) as (client, _):
            for i in range(MAX_ANONYMOUS_RESENDS):
                response = await client.post(RESEND, json={"email": f"nobody{i}@northwind.test"})
                assert response.status_code == HTTPStatus.ACCEPTED

            refused = await client.post(RESEND, json={"email": EMAIL})

            assert refused.status_code == HTTPStatus.TOO_MANY_REQUESTS
            assert int(refused.headers["retry-after"]) > 0

    asyncio.run(check())


def test_one_inbox_cannot_be_sent_a_message_every_few_seconds() -> None:
    """Per address, and invisible: going over it answers 202 with nothing
    sent, rather than a 429 that would say something about the address."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _account(db, verified=False)

            for _ in range(MAX_EMAILS_PER_ADDRESS + 1):
                response = await client.post(RESEND, json={"email": EMAIL})
                assert response.status_code == HTTPStatus.ACCEPTED
                await a_minute_passes()

            assert len(inbox.verification_codes) == MAX_EMAILS_PER_ADDRESS

    asyncio.run(check())


def test_a_new_code_waits_a_minute_after_the_last() -> None:
    """Inside the minute: 202 as ever, nothing sent, and the hour's allowance
    untouched, so a burst of clicks cannot use it up for the address's owner."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            await _signup_waiting(client)

            for _ in range(MAX_EMAILS_PER_ADDRESS):
                response = await client.post(RESEND, json={"email": EMAIL})
                assert response.status_code == HTTPStatus.ACCEPTED
            assert len(inbox.verification_codes) == 1

            await a_minute_passes()
            await client.post(RESEND, json={"email": EMAIL})
            assert len(inbox.verification_codes) == 2

    asyncio.run(check())


def test_the_address_is_never_in_the_log() -> None:
    """The rule against personal data in logs has no exemption for the event
    that is *about* an address."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _account(db, verified=False)
            configure_logging("INFO")
            output = capture_logs()

            await client.post(RESEND, json={"email": EMAIL})

            assert EMAIL not in json.dumps(log_lines(output))

    asyncio.run(check())


def test_me_says_whether_the_address_is_confirmed() -> None:
    """Every signed-in HR is confirmed, so this is a fact the app can show
    rather than a state it has to handle."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            assert (await client.get("/auth/me")).json()["emailVerified"] is True

    asyncio.run(check())


def test_nothing_is_sent_twice_for_one_request() -> None:
    """One request, one email: the count is what the allowance is spent on."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _account(db, verified=False)

            await client.post(RESEND, json={"email": EMAIL})
            await a_minute_passes()
            await client.post(RESEND, json={"email": EMAIL})

            assert len(inbox.verification_codes) == 2
            db.expire_all()
            recorded = await db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == VERIFICATION_RESENT)
            )
            assert recorded == 2

    asyncio.run(check())


class BrokenMailer:
    """A provider having a bad minute."""

    async def send_verification_code(self, *, email: str, code: str, minutes: int) -> None:
        raise MailerError("the provider refused the send with HTTP 500")

    async def send_sign_in_code(self, *, email: str, code: str, minutes: int) -> None:
        raise MailerError("the provider refused the send with HTTP 500")

    async def send_password_reset_code(self, *, email: str, code: str, minutes: int) -> None:
        raise MailerError("the provider refused the send with HTTP 500")

    async def send_password_changed(self, **_: str | bool) -> None:
        raise MailerError("the provider refused the send with HTTP 500")

    async def send_welcome(self, **_: str | int) -> None:
        raise MailerError("the provider refused the send with HTTP 500")

    async def send_interview_invite(self, **_: object) -> None:
        raise MailerError("the provider refused the send with HTTP 500")

    async def send_interview_result(self, **_: object) -> None:
        raise MailerError("the provider refused the send with HTTP 500")

    async def send_feedback(self, **_: str | None) -> None:
        raise MailerError("the provider refused the send with HTTP 500")


def test_a_failed_send_is_logged_and_the_answer_does_not_change() -> None:
    """The code goes after the response, so that how long the answer takes
    cannot say whether the address was sent anything. The cost is that a
    failure is not the caller's to see: it is logged, counted by the mailer
    and paged on, and pressing the button again is the recovery."""

    async def check() -> None:
        async with committing_api(mailer=BrokenMailer()) as (client, db):
            await _account(db, verified=False)
            configure_logging("INFO")
            output = capture_logs()

            response = await client.post(RESEND, json={"email": EMAIL})

            assert response.status_code == HTTPStatus.ACCEPTED
            events = [line.get("event") for line in log_lines(output)]
            assert "auth.verification_email_failed" in events

    asyncio.run(check())
