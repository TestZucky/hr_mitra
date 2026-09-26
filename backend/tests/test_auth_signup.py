"""`POST /auth/register` end to end.

The thing these mostly protect is a negative: that the endpoint never says
whether an address already has an account. For a hiring product that leak is
not abstract — it tells you who is hiring.
"""

import asyncio
import time
from datetime import UTC, datetime
from http import HTTPStatus

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.mailer import MailerError
from app.features.audit_logs.model import AuditLog
from app.features.auth.service import SIGNED_UP, SIGNUP_DUPLICATE
from app.features.hr_users.model import HrUser
from app.features.hr_users.passwords import MIN_PASSWORD_LENGTH, PASSWORD_RULES
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"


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

    async def send_interview_invite(self, **_: str) -> None:
        raise MailerError("the provider refused the send with HTTP 500")

    async def send_interview_result(self, **_: str) -> None:
        raise MailerError("the provider refused the send with HTTP 500")


async def _register(
    client: AsyncClient,
    email: str = EMAIL,
    password: str = PHRASE,
    company_name: str | None = None,
) -> Response:
    body: dict[str, object] = {"name": "Asha Menon", "email": email, "password": password}
    if company_name is not None:
        body["companyName"] = company_name
    return await client.post("/auth/register", json=body)


async def _verify(db: AsyncSession, email: str) -> None:
    """Confirm the address as typing the code does, so the account can
    sign in — which is what most of these then go on to check."""
    db.expire_all()
    hr_user = (await db.scalars(select(HrUser).where(HrUser.email == email))).one()
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()


async def _count(db: AsyncSession, model: type[HrUser] | type[AuditLog]) -> int:
    db.expire_all()  # written by another connection since this one last looked
    return (await db.scalars(select(func.count()).select_from(model))).one()


def test_registering_creates_an_account_that_can_sign_in() -> None:
    """The point of the endpoint, and the proof that the password was stored
    in a form `verify_password` accepts rather than merely stored."""

    async def check() -> None:
        async with committing_api() as (client, db):
            assert (await _register(client)).status_code == HTTPStatus.ACCEPTED

            assert await _count(db, HrUser) == 1
            await _verify(db, EMAIL)
            signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
            assert signed_in.status_code == HTTPStatus.NO_CONTENT

    asyncio.run(check())


def test_a_taken_address_answers_exactly_as_a_free_one_does() -> None:
    """The enumeration leak this endpoint exists to not have."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()

            response = await _register(client)

            assert response.status_code == HTTPStatus.ACCEPTED
            assert response.content == b""
            # And no second account, whatever the answer says.
            assert await _count(db, HrUser) == 1

    asyncio.run(check())


def test_a_taken_address_costs_the_same_work_as_a_free_one() -> None:
    """The timing half of the same rule: hashing happens before the address is
    looked at, so a quick answer cannot mean 'already registered'."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await register_hr(db, EMAIL, PHRASE)
            await db.commit()

            started = time.perf_counter()
            await _register(client)
            taken = time.perf_counter() - started

            started = time.perf_counter()
            await _register(client, email="someone.else@northwind.test")
            free = time.perf_counter() - started

            # Both hash a password, so neither can be an order of magnitude
            # quicker than the other. A floor comparison rather than an exact
            # one, because scheduler noise is not a bug.
            assert taken > free / 4

    asyncio.run(check())


def test_both_outcomes_leave_a_trail_and_the_duplicate_names_the_owner() -> None:
    """Which is how the real owner can later be told somebody tried."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(client)
            await _register(client)  # same address again

            db.expire_all()
            entries = (await db.scalars(select(AuditLog).order_by(AuditLog.id))).all()
            assert [entry.action for entry in entries] == [SIGNED_UP, SIGNUP_DUPLICATE]
            assert entries[1].hr_user_id == entries[0].hr_user_id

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
        async with committing_api() as (client, db):
            for i in range(_max_attempts()):
                response = await _register(client, email=f"hr{i}@northwind.test")
                assert response.status_code == HTTPStatus.ACCEPTED

            refused = await _register(client, email="one.too.many@northwind.test")

            assert refused.status_code == HTTPStatus.TOO_MANY_REQUESTS
            assert int(refused.headers["retry-after"]) > 0
            assert await _count(db, HrUser) == _max_attempts()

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
    ],
    ids=[
        "no password",
        "no email",
        "no name",
        "short password",
        "password missing most of the rules",
        "unknown field",
    ],
)
def test_a_malformed_request_creates_nothing(body: dict[str, object]) -> None:
    """The unknown field matters most here: silently ignoring `role` would let
    a client believe it had asked for something (D10 removed roles)."""

    async def check() -> None:
        async with committing_api() as (client, db):
            response = await client.post("/auth/register", json=body)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert await _count(db, HrUser) == 0

    asyncio.run(check())


def test_a_new_account_starts_unverified_and_cannot_sign_in_yet() -> None:
    """D4: an open signup has to treat the address as a claim, and T06.4c makes
    proving it the price of the first sign-in.

    The refusal says so — `EMAIL_NOT_VERIFIED` rather than the one message
    every other failure gets — because it is only reachable by somebody who
    already typed the right password, so it gives nothing away.
    """

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(client)

            db.expire_all()
            hr_user = (await db.scalars(select(HrUser))).one()
            assert hr_user.email_verified_at is None

            refused = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
            assert refused.status_code == HTTPStatus.FORBIDDEN
            assert refused.json()["code"] == "EMAIL_NOT_VERIFIED"

            await _verify(db, EMAIL)
            signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
            assert signed_in.status_code == HTTPStatus.NO_CONTENT

    asyncio.run(check())


def test_the_company_is_optional_and_kept_when_it_is_given() -> None:
    """Asked for on the form because most people will already be typing; not
    required, because nothing about screening a CV needs to know it."""

    async def check() -> None:
        async with committing_api() as (client, db):
            assert (await _register(client, company_name="Northwind")).status_code == (
                HTTPStatus.ACCEPTED
            )
            assert (
                await _register(client, email="no.company@northwind.test")
            ).status_code == HTTPStatus.ACCEPTED

            db.expire_all()
            by_email = {
                hr_user.email: hr_user.company_name
                for hr_user in (await db.scalars(select(HrUser))).all()
            }
            assert by_email[EMAIL] == "Northwind"
            assert by_email["no.company@northwind.test"] is None

    asyncio.run(check())


def test_a_blank_company_is_nobody_rather_than_a_company_called_nothing() -> None:
    """A form posts what is in the box, and an empty box is somebody who did
    not answer."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(client, company_name="   ")

            db.expire_all()
            assert (await db.scalars(select(HrUser))).one().company_name is None

    asyncio.run(check())


def test_a_provider_outage_does_not_cost_somebody_their_account() -> None:
    """**The decision T34.2 made, and the reason it is not the obvious one.**

    Letting a failed send reach the request would roll the whole signup back,
    and the person on the form would be told to try again — against a provider
    that is still down, having lost the account they just made. They can sign
    ask for a new code from the same screen, which is a click. So the account
    is kept, the answer is the same 202 as ever, and the trail says they
    signed up, because they did.
    """

    async def check() -> None:
        async with committing_api(mailer=BrokenMailer()) as (client, db):
            response = await _register(client)

            assert response.status_code == HTTPStatus.ACCEPTED
            assert await _count(db, HrUser) == 1
            assert await _count(db, AuditLog) == 1

            # And it is a real account, not a husk: the recovery path is asking
            # for a new code from the same screen, which needs no
            # session. It is honest about the provider still being down —
            # unlike the signup, there is nothing here to lose by failing.
            again = await client.post("/auth/resend-verification", json={"email": EMAIL})
            assert again.status_code == HTTPStatus.SERVICE_UNAVAILABLE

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
