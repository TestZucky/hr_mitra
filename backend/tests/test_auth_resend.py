"""`POST /auth/resend-verification`, and the flag that makes it findable.

The endpoint takes no address, because the caller is signed in — an unverified
HR can sign in, they simply cannot spend anything. So there is nobody to
enumerate here, and the interesting questions are the other ones: does a link
actually go out, is it refused when it would achieve nothing, and can it be used
to send somebody a message every few seconds.
"""

import asyncio
import json
from datetime import UTC, datetime
from http import HTTPStatus

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logs import configure_logging
from app.features.audit_logs.model import AuditLog
from app.features.auth.mailer import MailerError
from app.features.auth.rate_limit import MAX_RESENDS
from app.features.auth.service import VERIFICATION_RESENT
from app.features.hr_users.model import HrUser
from tests.conftest import capture_logs, log_lines
from tests.database import committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"
# Not named for what it is: ruff reads that as a credential left in the source.
PHRASE = "correct horse battery staple"

RESEND = "/auth/resend-verification"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in(client: AsyncClient, db: AsyncSession, *, verified: bool = False) -> None:
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    if verified:
        hr_user = await db.get(HrUser, hr_user_id)
        assert hr_user is not None
        hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()

    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


def _links(output: object) -> list[str]:
    return [
        entry["link"]
        for entry in log_lines(output)  # type: ignore[arg-type]
        if entry.get("event") == "auth.verification_link"
    ]


def test_an_unverified_caller_gets_the_link_again() -> None:
    """The whole point. Signing in works unverified, so this is reachable by
    exactly the person who needs it."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            configure_logging("INFO")
            output = capture_logs()

            response = await client.post(RESEND)

            assert response.status_code == HTTPStatus.ACCEPTED
            assert len(_links(output)) == 1

    asyncio.run(check())


def test_a_verified_caller_is_told_nothing_different_and_sent_nothing() -> None:
    """A link would achieve nothing for an address that is already confirmed.
    Same 202, so the screen has one answer to handle rather than two that mean
    the same to whoever is reading it."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db, verified=True)
            configure_logging("INFO")
            output = capture_logs()

            response = await client.post(RESEND)

            assert response.status_code == HTTPStatus.ACCEPTED
            assert _links(output) == []

    asyncio.run(check())


def test_a_signed_out_caller_gets_nowhere() -> None:
    """No address in the body means the session is the only way to say whose
    link this is — so without one there is nothing to send."""

    async def check() -> None:
        async with committing_api() as (client, _):
            response = await client.post(RESEND)

            assert response.status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_the_resend_is_recorded_against_the_account() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            await client.post(RESEND)

            db.expire_all()
            entry = (
                await db.scalars(select(AuditLog).where(AuditLog.action == VERIFICATION_RESENT))
            ).one()
            assert entry.hr_user_id is not None
            assert entry.ip_address

    asyncio.run(check())


def test_it_cannot_be_used_to_send_somebody_a_message_every_few_seconds() -> None:
    """Per account, not per address: there is nobody to enumerate, and what is
    worth stopping is this API being pointed at one inbox."""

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


def test_an_already_verified_account_still_spends_its_allowance() -> None:
    """Otherwise asking repeatedly costs nothing in that state, and a limit that
    is free to avoid is worth nothing."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db, verified=True)

            for _ in range(MAX_RESENDS):
                assert (await client.post(RESEND)).status_code == HTTPStatus.ACCEPTED

            assert (await client.post(RESEND)).status_code == HTTPStatus.TOO_MANY_REQUESTS

    asyncio.run(check())


def test_the_address_is_never_in_the_log() -> None:
    """The rule against personal data in logs has no exemption for the event
    that is *about* an address."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            configure_logging("INFO")
            output = capture_logs()

            await client.post(RESEND)

            assert EMAIL not in json.dumps(log_lines(output))

    asyncio.run(check())


def test_me_says_whether_the_address_is_confirmed() -> None:
    """What the app needs to tell an unverified HR what to do *before* they are
    refused something, rather than after."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            before = await client.get("/auth/me")
            assert before.json()["emailVerified"] is False

            db.expire_all()
            hr_user = (await db.scalars(select(HrUser))).one()
            hr_user.email_verified_at = datetime.now(UTC)
            await db.commit()

            after = await client.get("/auth/me")
            assert after.json()["emailVerified"] is True

    asyncio.run(check())


def test_nothing_is_sent_twice_for_one_request() -> None:
    """One request, one email — the count is what the allowance is spent on."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            configure_logging("INFO")
            output = capture_logs()

            await client.post(RESEND)
            await client.post(RESEND)

            assert len(_links(output)) == 2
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

    async def send_verification_link(self, *, email: str, link: str) -> None:
        raise MailerError("the provider refused the send with HTTP 500")


def test_a_failed_send_is_said_out_loud_here() -> None:
    """**The opposite decision to the one signup makes, for the opposite
    reason.** There is no account to lose and nothing else this request was
    for, so a 202 would be telling somebody a link is on its way when none is.
    The request rolls back with it, which takes the "resent" trail entry that
    never happened — the only honest record of a link that was not sent.
    """

    async def check() -> None:
        async with committing_api(mailer=BrokenMailer()) as (client, db):
            await _sign_in(client, db)

            response = await client.post(RESEND)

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
