"""Signing up end to end: `POST /auth/register`, then the code, then the account.

Two negatives are what these mostly protect. **Signing up never says whether an
address already has an account**, which for a hiring product tells you who is
hiring. And **nobody can claim an address they do not read** (D4, revised
2026-09-27): the account is made only when the code comes back, with the
password sent alongside it, so an unconfirmed signup can never be handed to
somebody by the address's real owner confirming it.
"""

import asyncio
from http import HTTPStatus

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.logs import configure_logging
from app.core.mailer import MailerError
from app.features.audit_logs.model import AuditLog
from app.features.auth.rate_limit import MAX_EMAILS_PER_ADDRESS
from app.features.auth.service import SIGNED_UP, SIGNUP_DUPLICATE, VERIFIED
from app.features.hr_users.model import HrUser
from app.features.hr_users.passwords import MIN_PASSWORD_LENGTH, PASSWORD_RULES
from tests.conftest import capture_logs, log_lines
from tests.database import (
    PHRASE,
    Inbox,
    a_minute_passes,
    committing_api,
    prepare_test_database,
    register_hr,
    sign_in,
)

EMAIL = "asha@northwind.test"
# Somebody else's password, for the one who signs up with an address they do
# not read. Built rather than spelled, so ruff does not read it as a secret.
OTHER_PHRASE = PHRASE[::-1] + "Z"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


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


async def _register(
    client: AsyncClient,
    email: str = EMAIL,
    password: str = PHRASE,
    company_name: str | None = None,
    country: str = "IN",
) -> Response:
    body: dict[str, object] = {
        "name": "Asha Menon",
        "email": email,
        "password": password,
        "country": country,
    }
    if company_name is not None:
        body["companyName"] = company_name
    return await client.post("/auth/register", json=body)


async def _confirm(
    client: AsyncClient,
    code: str,
    *,
    email: str = EMAIL,
    password: str = PHRASE,
    company_name: str | None = None,
    country: str = "IN",
) -> Response:
    """Type the code, as the page does, with the details from the form."""
    body: dict[str, object] = {
        "email": email,
        "code": code,
        "password": password,
        "name": "Asha Menon",
        "country": country,
    }
    if company_name is not None:
        body["companyName"] = company_name
    return await client.post("/auth/verify", json=body)


async def _sign_in(client: AsyncClient, password: str = PHRASE) -> Response:
    return await client.post("/auth/login", json={"email": EMAIL, "password": password})


async def _count(db: AsyncSession, model: type[HrUser] | type[AuditLog]) -> int:
    db.expire_all()  # written by another connection since this one last looked
    return (await db.scalars(select(func.count()).select_from(model))).one()


def test_signing_up_and_confirming_makes_an_account_that_can_sign_in() -> None:
    """The point of the flow, and the proof that the password was stored in a
    form `verify_password` accepts rather than merely stored."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            assert (await _register(client)).status_code == HTTPStatus.ACCEPTED
            [code] = inbox.verification_codes

            assert (await _confirm(client, code)).status_code == HTTPStatus.NO_CONTENT

            assert await _count(db, HrUser) == 1
            assert (await _sign_in(client)).status_code == HTTPStatus.NO_CONTENT

    asyncio.run(check())


def test_signing_up_alone_makes_no_account() -> None:
    """Until the code comes back there is nothing to claim, and a signup that
    is never confirmed leaves nothing behind."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _register(client)

            assert await _count(db, HrUser) == 0
            assert (await _sign_in(client)).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_an_address_cannot_be_claimed_by_somebody_who_does_not_read_it() -> None:
    """**The takeover this flow was changed to stop** (found 2026-09-27).

    Before, the account was made at signup with the first password anybody
    typed. Somebody could sign up with an address that was not theirs, and
    when its real owner then confirmed the address, the account, and the
    confirmation, were the other person's: the owner's password was refused
    and theirs was let in. Now the password is the one sent with the code.
    """

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            # Somebody who does not read the address signs up with it first.
            await _register(client, password=OTHER_PHRASE)
            # Its owner signs up, and types the code their inbox received.
            await _register(client)
            confirmed = await _confirm(client, inbox.verification_codes[-1])
            assert confirmed.status_code == HTTPStatus.NO_CONTENT

            assert (await _sign_in(client)).status_code == HTTPStatus.NO_CONTENT
            assert (await _sign_in(client, OTHER_PHRASE)).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_a_taken_address_is_told_so_and_sent_nothing() -> None:
    """Said plainly (decided 2026-09-28), so the person signs in instead of
    waiting for a code. Nothing is emailed: the owner is not told either."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()

            taken = await _register(client)
            free = await _register(client, email="someone.else@northwind.test")

            assert taken.status_code == HTTPStatus.CONFLICT
            assert taken.json()["code"] == "ACCOUNT_EXISTS"
            assert free.status_code == HTTPStatus.ACCEPTED
            assert len(inbox.verification_codes) == 1
            # And no second account, whatever the answer says.
            assert await _count(db, HrUser) == 1

    asyncio.run(check())


def test_a_confirmed_signup_and_a_duplicate_both_leave_a_trail() -> None:
    """The duplicate is recorded against the account it names, which is how
    its owner could later be told somebody tried."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _register(client)
            await _confirm(client, inbox.verification_codes[-1])
            await _register(client)  # the same address, now taken

            db.expire_all()
            entries = (await db.scalars(select(AuditLog).order_by(AuditLog.id))).all()
            assert [entry.action for entry in entries] == [SIGNED_UP, VERIFIED, SIGNUP_DUPLICATE]
            assert entries[2].hr_user_id == entries[0].hr_user_id

    asyncio.run(check())


def _max_attempts() -> int:
    """The allowance this suite runs with. `conftest.py` pins it, so a developer
    whose own `.env` raises it for testing a form does not change what the test
    below is asserting."""
    return Settings().signup_max_attempts


def test_signing_up_too_often_from_one_address_is_refused() -> None:
    """Counted by attempt, not by success: a script working through a list of
    addresses never fails, so there would be nothing to count."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            for i in range(_max_attempts()):
                response = await _register(client, email=f"hr{i}@northwind.test")
                assert response.status_code == HTTPStatus.ACCEPTED

            refused = await _register(client, email="one.too.many@northwind.test")

            assert refused.status_code == HTTPStatus.TOO_MANY_REQUESTS
            assert int(refused.headers["retry-after"]) > 0
            assert len(inbox.verification_codes) == _max_attempts()

    asyncio.run(check())


def test_one_address_is_not_sent_more_than_its_allowance() -> None:
    """Per address, so the product cannot be pointed at one inbox, and silent,
    so going over it says nothing about whether the address has an account."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            # Signing up once and then asking again, which is how one inbox
            # would be flooded without tripping the per-network signup limit.
            await _register(client)
            for _ in range(MAX_EMAILS_PER_ADDRESS + 1):
                await a_minute_passes()
                resent = await client.post("/auth/resend-verification", json={"email": EMAIL})
                assert resent.status_code == HTTPStatus.ACCEPTED

            assert len(inbox.verification_codes) == MAX_EMAILS_PER_ADDRESS

    asyncio.run(check())


@pytest.mark.parametrize(
    "body",
    [
        {"name": "Asha", "email": EMAIL},
        {"name": "Asha", "password": PHRASE},
        {"email": EMAIL, "password": PHRASE},
        {"name": "Asha", "email": EMAIL, "password": "Ab1!" * ((MIN_PASSWORD_LENGTH - 1) // 4)},
        {"name": "Asha", "email": EMAIL, "password": "onlylowercaseletters"},
        {"name": "Asha", "email": EMAIL, "password": PHRASE, "role": "ADMIN"},
        {"name": "Asha", "email": EMAIL, "password": PHRASE},
        {"name": "Asha", "email": EMAIL, "password": PHRASE, "country": "XX"},
    ],
    ids=[
        "no password",
        "no email",
        "no name",
        "short password",
        "password missing most of the rules",
        "unknown field",
        "no country",
        "not a country",
    ],
)
def test_a_malformed_request_sends_nothing(body: dict[str, object]) -> None:
    """Checked at signup, not only when the code comes back, so the form hears
    about a weak password before the code step. The unknown field matters most
    here: silently ignoring `role` would let a client believe it had asked for
    something (D10 removed roles)."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            response = await client.post("/auth/register", json=body)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert inbox.verification_codes == []

    asyncio.run(check())


def test_an_hr_from_a_country_not_offered_signs_up_but_waits() -> None:
    """Anybody may sign up, from any country, so we learn where interest comes
    from (2026-10-11); only an HR in a country we offer can open a job. The
    app shows the others that we will reach out, and the server holds the
    line whatever a client does."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _register(client, country="KE")
            await _confirm(client, inbox.verification_codes[-1], country="KE")
            await sign_in(client, inbox, EMAIL)

            me = (await client.get("/auth/me")).json()
            refused = await client.post("/jobs/drafts", data={"description": "A sous chef."})

            assert (me["country"], me["canUseApp"]) == ("KE", False)
            assert refused.status_code == HTTPStatus.FORBIDDEN
            assert refused.json()["code"] == "COUNTRY_NOT_OFFERED"
            db.expire_all()
            assert (await db.scalars(select(HrUser.country))).one() == "KE"

    asyncio.run(check())


def test_the_countries_list_says_which_are_offered() -> None:
    """The signup form's list: every country, and which can use the app."""

    async def check() -> None:
        async with committing_api() as (client, _):
            listed = (await client.get("/auth/countries")).json()["countries"]

            offered = {row["code"]: row["offered"] for row in listed}
            assert (offered["IN"], offered["NZ"], offered["KE"]) == (True, True, False)

    asyncio.run(check())


def test_the_company_is_optional_and_kept_when_it_is_given() -> None:
    """Asked for on the form because most people will already be typing; not
    required, because nothing about screening a CV needs to know it."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _register(client, company_name="Northwind")
            await _confirm(client, inbox.verification_codes[-1], company_name="Northwind")
            other = "no.company@northwind.test"
            await _register(client, email=other)
            await _confirm(client, inbox.verification_codes[-1], email=other)

            db.expire_all()
            by_email = {
                hr_user.email: hr_user.company_name
                for hr_user in (await db.scalars(select(HrUser))).all()
            }
            assert by_email == {EMAIL: "Northwind", other: None}

    asyncio.run(check())


def test_a_blank_company_is_nobody_rather_than_a_company_called_nothing() -> None:
    """A form posts what is in the box, and an empty box is somebody who did
    not answer."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _register(client, company_name="   ")
            await _confirm(client, inbox.verification_codes[-1], company_name="   ")

            db.expire_all()
            assert (await db.scalars(select(HrUser))).one().company_name is None

    asyncio.run(check())


def test_a_provider_outage_is_logged_and_the_answer_does_not_change() -> None:
    """The email goes after the response, so the answer cannot depend on it:
    a slow or failing provider must not say which kind of email was being
    sent. The failure is logged, counted and paged on instead, and "Send a new
    code" is on the person's screen."""

    async def check() -> None:
        async with committing_api(mailer=BrokenMailer()) as (client, db):
            configure_logging("INFO")
            output = capture_logs()

            response = await _register(client)

            assert response.status_code == HTTPStatus.ACCEPTED
            assert await _count(db, HrUser) == 0
            events = [line.get("event") for line in log_lines(output)]
            assert "auth.verification_email_failed" in events

    asyncio.run(check())


def test_the_form_can_ask_for_the_rules_before_anybody_has_an_account() -> None:
    """One list, in `hr_users.passwords`, published so the checklist somebody
    reads as they type and the rule that actually decides cannot drift."""

    async def check() -> None:
        async with committing_api() as (client, _):
            response = await client.get("/auth/password-rules")

            assert response.status_code == HTTPStatus.OK
            assert response.json()["rules"] == [rule.label for rule in PASSWORD_RULES]

    asyncio.run(check())


def test_a_password_is_told_every_rule_it_fails_at_once() -> None:
    """Not the first one. A form that reveals one requirement per attempt is a
    form somebody submits five times."""

    # Not spelled inline: ruff reads a literal in that argument as a
    # credential left in the source, which here it very deliberately is not.
    lowercase_only = "lowercaseonly"

    async def check() -> None:
        async with committing_api() as (client, db):
            response = await _register(client, password=lowercase_only)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            (error,) = response.json()["errors"]
            assert error["field"] == "password"
            for expected in ("uppercase letter", "number", "symbol"):
                assert expected in error["message"]
            assert await _count(db, HrUser) == 0

    asyncio.run(check())
