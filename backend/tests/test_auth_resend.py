"""`POST /auth/resend-verification`, and the flag that makes it findable.

**Two callers, one answer.** A signed-in HR sends no body and the address comes
from their session — there is nobody to enumerate there. Somebody whose
sign-in was refused for an unconfirmed address (T06.4c) has no session yet and
sends the address they just typed, which is the path with an enumeration leak
to not have: an unknown address, a known one and an already-confirmed one all
answer 202.

The other questions are the same either way: does a code actually go out, is it
refused when it would achieve nothing, and can it be used to send somebody a
message every few seconds.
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
from app.features.auth.rate_limit import MAX_ANONYMOUS_RESENDS, MAX_RESENDS
from app.features.auth.service import VERIFICATION_RESENT
from tests.conftest import capture_logs, log_lines
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"

RESEND = "/auth/resend-verification"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _account(db: AsyncSession, *, verified: bool) -> None:
    """One HR, confirmed or not. **Unverified accounts are not signed in**:
    that is the whole state this endpoint exists for, and sign-in is refused
    in it."""
    await register_hr(db, EMAIL, PHRASE, verified=verified)
    await db.commit()


async def _sign_in(client: AsyncClient, db: AsyncSession) -> None:
    await _account(db, verified=True)
    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


def _codes(output: object) -> list[str]:
    return [
        entry["code"]
        for entry in log_lines(output)  # type: ignore[arg-type]
        if entry.get("event") == "auth.verification_code"
    ]


def test_an_unverified_caller_gets_a_new_code_without_a_session() -> None:
    """The whole point, and the state somebody is actually in: sign-in was just
    refused, so there is no session and the address they typed is all they
    have."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _account(db, verified=False)
            configure_logging("INFO")
            output = capture_logs()

            response = await client.post(RESEND, json={"email": EMAIL})

            assert response.status_code == HTTPStatus.ACCEPTED
            assert len(_codes(output)) == 1

    asyncio.run(check())


def test_an_unknown_address_answers_exactly_as_a_known_one_does() -> None:
    """The enumeration leak this path must not have. Saying "no such account"
    here would tell anybody who has one — and for a hiring product that is
    telling them who is hiring."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _account(db, verified=False)
            configure_logging("INFO")
            output = capture_logs()

            known = await client.post(RESEND, json={"email": EMAIL})
            unknown = await client.post(RESEND, json={"email": "nobody@northwind.test"})

            assert known.status_code == unknown.status_code == HTTPStatus.ACCEPTED
            assert known.content == unknown.content == b""
            # And only the one that exists actually sent anything.
            assert len(_codes(output)) == 1

    asyncio.run(check())


def test_a_signed_in_caller_needs_no_address() -> None:
    """The session says whose code it is, so there is nothing to mistype."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            assert (await client.post(RESEND)).status_code == HTTPStatus.ACCEPTED

    asyncio.run(check())


def test_a_verified_caller_is_told_nothing_different_and_sent_nothing() -> None:
    """A code would achieve nothing for an address that is already confirmed.
    Same 202, so the screen has one answer to handle rather than two that mean
    the same to whoever is reading it."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            configure_logging("INFO")
            output = capture_logs()

            response = await client.post(RESEND)

            assert response.status_code == HTTPStatus.ACCEPTED
            assert _codes(output) == []

    asyncio.run(check())


def test_a_caller_with_neither_session_nor_address_is_told_nothing_different() -> None:
    """There is nothing to send, and saying so in a different status would only
    be one more thing for a client to branch on."""

    async def check() -> None:
        async with committing_api() as (client, _):
            configure_logging("INFO")
            output = capture_logs()

            response = await client.post(RESEND)

            assert response.status_code == HTTPStatus.ACCEPTED
            assert _codes(output) == []

    asyncio.run(check())


def test_the_resend_is_recorded_against_the_account() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _account(db, verified=False)

            await client.post(RESEND, json={"email": EMAIL})

            db.expire_all()
            entry = (
                await db.scalars(select(AuditLog).where(AuditLog.action == VERIFICATION_RESENT))
            ).one()
            assert entry.hr_user_id is not None
            assert entry.ip_address

    asyncio.run(check())


def test_it_cannot_be_used_to_send_somebody_a_message_every_few_seconds() -> None:
    """Per account for a caller who has one: what is worth stopping is this API
    being pointed at one inbox."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            for _ in range(MAX_RESENDS):
                assert (await client.post(RESEND)).status_code == HTTPStatus.ACCEPTED

            refused = await client.post(RESEND)

            assert refused.status_code == HTTPStatus.TOO_MANY_REQUESTS
            # The number of seconds to wait, so the screen can say how long.
            assert int(refused.headers["retry-after"]) > 0

    asyncio.run(check())


def test_a_caller_with_no_session_is_limited_on_themselves() -> None:
    """Counting per address would make "is this one limited yet?" a way to ask
    whether it has an account — which is the leak the 202 exists to close."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _account(db, verified=False)

            for i in range(MAX_ANONYMOUS_RESENDS):
                # Different addresses, none of which has an account: if the
                # limit were on the address this would never trip.
                response = await client.post(RESEND, json={"email": f"nobody{i}@northwind.test"})
                assert response.status_code == HTTPStatus.ACCEPTED

            refused = await client.post(RESEND, json={"email": EMAIL})

            assert refused.status_code == HTTPStatus.TOO_MANY_REQUESTS
            assert int(refused.headers["retry-after"]) > 0

    asyncio.run(check())


def test_the_per_account_limit_still_holds_for_a_caller_with_no_session() -> None:
    """And it is invisible: going over it answers 202 with nothing sent, rather
    than the 429 that would say this address has an account."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _account(db, verified=False)
            for _ in range(MAX_RESENDS):
                assert (
                    await client.post(RESEND, json={"email": EMAIL})
                ).status_code == HTTPStatus.ACCEPTED

            configure_logging("INFO")
            output = capture_logs()
            response = await client.post(RESEND, json={"email": EMAIL})

            assert response.status_code == HTTPStatus.ACCEPTED
            assert _codes(output) == []

    asyncio.run(check())


def test_an_already_verified_account_still_spends_its_allowance() -> None:
    """Otherwise asking repeatedly costs nothing in that state, and a limit that
    is free to avoid is worth nothing."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            for _ in range(MAX_RESENDS):
                assert (await client.post(RESEND)).status_code == HTTPStatus.ACCEPTED

            assert (await client.post(RESEND)).status_code == HTTPStatus.TOO_MANY_REQUESTS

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
    """Every signed-in HR is confirmed now that T06.4c gates the sign-in, so
    this is a fact the app can show rather than a state it has to handle. It
    stays on the payload because it is cheap and because a client should not
    have to infer it from being allowed in."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            assert (await client.get("/auth/me")).json()["emailVerified"] is True

    asyncio.run(check())


def test_nothing_is_sent_twice_for_one_request() -> None:
    """One request, one email — the count is what the allowance is spent on."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _account(db, verified=False)
            configure_logging("INFO")
            output = capture_logs()

            await client.post(RESEND, json={"email": EMAIL})
            await client.post(RESEND, json={"email": EMAIL})

            assert len(_codes(output)) == 2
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

    async def send_interview_invite(self, **_: str) -> None:
        raise MailerError("the provider refused the send with HTTP 500")

    async def send_interview_result(self, **_: str) -> None:
        raise MailerError("the provider refused the send with HTTP 500")


def test_a_failed_send_is_said_out_loud_here() -> None:
    """**The opposite decision to the one signup makes, for the opposite
    reason.** There is no account to lose and nothing else this request was
    for, so a 202 would be telling somebody a code is on its way when none is.
    The request rolls back with it, which takes the "resent" trail entry that
    never happened — the only honest record of a code that was not sent.
    """

    async def check() -> None:
        async with committing_api(mailer=BrokenMailer()) as (client, db):
            await _account(db, verified=False)

            response = await client.post(RESEND, json={"email": EMAIL})

            assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
            assert response.json()["code"] == "SERVICE_UNAVAILABLE"
            db.expire_all()
            resent = await db.scalars(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == VERIFICATION_RESENT)
            )
            assert resent.one() == 0

    asyncio.run(check())
