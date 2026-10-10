"""`PATCH /auth/me`, an HR changing what the account says about them.

Two fields, and the rest of the row is the point: an endpoint that edits the
account is one address-change away from being a way to take somebody else's
account over, so **what it refuses is what earns the tests here**, the email,
the verification, and anything else a body might carry.

The rest is PATCH actually meaning PATCH: a field left out is left alone, and an
explicit null on the company is how an HR says they no longer have one.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.audit_logs.model import AuditLog
from app.features.auth.service import PROFILE_UPDATED
from app.features.hr_users.model import HrUser
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in(client: AsyncClient, db: AsyncSession) -> None:
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    # `register_hr` names everybody "Demo HR"; these tests are about a name
    # changing, so it needs to start as something a change is visible against.
    hr_user.name = "Asha Menon"
    hr_user.company_name = "Northwind Analytics"
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


async def _patch(client: AsyncClient, **changes: Any) -> Response:
    return await client.patch("/auth/me", json=changes)


async def _me(client: AsyncClient) -> dict[str, Any]:
    response = await client.get("/auth/me")
    assert response.status_code == HTTPStatus.OK
    body: dict[str, Any] = response.json()
    return body


def test_a_name_and_a_company_can_be_changed() -> None:
    """And the answer is the whole profile, so the shell can redraw the name
    without a second request."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await _patch(client, name="Asha R Menon", companyName="Northwind Group")

            assert response.status_code == HTTPStatus.OK
            assert response.json() == {
                "name": "Asha R Menon",
                "email": EMAIL,
                "companyName": "Northwind Group",
                "emailVerified": True,
                "isOwner": False,
                "country": "IN",
                "canUseApp": True,
            }
            assert await _me(client) == response.json()

    asyncio.run(check())


def test_a_field_left_out_is_left_alone() -> None:
    """The whole difference between PATCH and PUT. A form that saves only the
    box somebody touched must not blank the one they did not."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            await _patch(client, name="Asha R Menon")

            assert (await _me(client))["companyName"] == "Northwind Analytics"

    asyncio.run(check())


def test_an_empty_company_means_they_no_longer_have_one() -> None:
    """A form posts what is in the box, and an empty box is not a company
    called "". Null and "" arrive at the same place, which is the only way
    clearing the field can work at all."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            blanked = await _patch(client, companyName="   ")

            assert blanked.status_code == HTTPStatus.OK
            assert blanked.json()["companyName"] is None
            assert (await _patch(client, companyName=None)).json()["companyName"] is None

    asyncio.run(check())


@pytest.mark.parametrize(
    "name",
    [None, "", "   "],
    ids=["explicit null", "empty", "only spaces"],
)
def test_a_name_cannot_be_taken_away(name: str | None) -> None:
    """An account with no name has nothing to put in the menu that opens this
    page. 422 and the field, so the form can say which box is wrong."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await _patch(client, name=name)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert response.json()["errors"][0]["field"] == "name"
            assert (await _me(client))["name"] == "Asha Menon"

    asyncio.run(check())


@pytest.mark.parametrize(
    "body",
    [
        {"email": "asha@elsewhere.test"},
        {"emailVerified": True},
        {"hrUserId": "00000000-0000-0000-0000-000000000000"},
        {"password": "Something-Else-1"},
    ],
    ids=["email", "verification", "owner", "password"],
)
def test_nothing_but_the_two_fields_is_accepted(body: dict[str, Any]) -> None:
    """**The reason this endpoint is worth being careful about.** The address is
    the login: an account whose email can be changed from a form is one an
    attacker with a borrowed session can move to an address of their own and
    then reset the password of. Refused by the schema, so it cannot depend on
    anybody remembering to ignore a field."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await client.patch("/auth/me", json=body)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert (await _me(client))["email"] == EMAIL

    asyncio.run(check())


def test_a_change_is_in_the_trail_and_a_no_op_is_not() -> None:
    """A line saying somebody changed their profile when they did not is worse
    than no line, and this endpoint is one a client could call on every blur."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            await _patch(client, name="Asha R Menon")
            empty = await _patch(client)

            assert empty.status_code == HTTPStatus.OK
            db.expire_all()
            actions = [
                entry.action
                for entry in (await db.scalars(select(AuditLog).order_by(AuditLog.id))).all()
            ]
            assert actions == ["auth.signed_in", PROFILE_UPDATED]

    asyncio.run(check())


def test_signing_out_is_the_end_of_editing() -> None:
    """The endpoint is the caller's own account and there is no id in it, so
    with no session there is nobody to edit."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            await client.post("/auth/logout")

            response = await _patch(client, name="Somebody Else")

            assert response.status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())
