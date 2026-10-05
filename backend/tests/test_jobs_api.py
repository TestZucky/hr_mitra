"""`POST /jobs` end to end, the first business endpoint.

It is also the template every later one follows, so what is checked here is as
much about the shape as about jobs: the owner comes from the session and not
the body, the pay band is refused by name, and creating something leaves a
trail.
"""

import asyncio
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import uuid7
from app.features.audit_logs.model import AuditLog
from app.features.hr_users.model import HrUser
from app.features.jobs.model import Job, JobStatus
from app.features.jobs.service import JOB_CREATED
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"

A_JOB: dict[str, Any] = {
    "title": "Senior Backend Engineer",
    "description": "Python and PostgreSQL, five years or more.",
    "department": "Engineering",
    "location": "Pune",
    "workMode": "HYBRID",
    "salaryPeriod": "YEAR",
    "salaryMin": 1800000,
    "salaryMax": 2400000,
    "experience": "5 to 8 years",
    "noticePeriod": "60 days",
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in(client: AsyncClient, db: AsyncSession, *, verified: bool = True) -> None:
    """An HR with a confirmed address, signed in. Committed, because the
    requests run on another connection and would otherwise see no account."""
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    await db.commit()

    if not verified:
        # Signing in is refused for an unconfirmed address (T06.4c), so a test
        # about what an unverified account may *do* has to open the session
        # first and take the confirmation away afterwards. What it is proving
        # is the second fence: the endpoints check for themselves rather than
        # trusting that nobody unverified could ever hold a session.
        signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
        assert signed_in.status_code == HTTPStatus.NO_CONTENT
        hr_user = await db.get(HrUser, hr_user_id)
        assert hr_user is not None
        hr_user.email_verified_at = None
        await db.commit()
        return

    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


async def _create(client: AsyncClient, **overrides: Any) -> Response:
    return await client.post("/jobs", json={**A_JOB, **overrides})


async def _count(db: AsyncSession, model: type[Job] | type[AuditLog]) -> int:
    db.expire_all()  # written by another connection since this one last looked
    return (await db.scalars(select(func.count()).select_from(model))).one()


def test_a_job_is_created_as_a_draft_and_comes_back() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await _create(client)

            assert response.status_code == HTTPStatus.CREATED
            body = response.json()
            assert body["title"] == "Senior Backend Engineer"
            assert (body["salaryMin"], body["salaryMax"]) == (1_800_000, 2_400_000)
            assert body["salaryPeriod"] == "YEAR"
            assert body["workMode"] == "HYBRID"
            # A new opening is a draft; publishing is a change to one that exists.
            assert body["status"] == JobStatus.DRAFT
            assert body["requirementsStatus"] == "PENDING"
            # Where the thing just made lives. `GET` on it arrives with T08.2.
            assert response.headers["location"] == f"/jobs/{body['id']}"
            assert await _count(db, Job) == 1

    asyncio.run(check())


def test_the_new_job_belongs_to_the_caller() -> None:
    """The body has no say in whose job this is, `Scope` stamps the owner."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            await _create(client)

            db.expire_all()
            job = (await db.scalars(select(Job))).one()
            hr_user = (await db.scalars(select(HrUser))).one()
            assert job.hr_user_id == hr_user.id

    asyncio.run(check())


def test_creating_a_job_is_recorded_against_the_job() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            created = await _create(client)

            db.expire_all()
            entry = (await db.scalars(select(AuditLog).where(AuditLog.action == JOB_CREATED))).one()
            assert entry.entity_type == "job"
            assert str(entry.entity_id) == created.json()["id"]
            assert entry.ip_address

    asyncio.run(check())


def test_signing_in_is_not_enough_if_the_address_is_unconfirmed() -> None:
    """Signup is open, so an unverified account is somebody who typed an
    address rather than somebody who has one (D4). 403, not 404: they are who
    they say they are and simply may not do this yet."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db, verified=False)

            response = await _create(client)

            assert response.status_code == HTTPStatus.FORBIDDEN
            assert response.json()["code"] == "EMAIL_NOT_VERIFIED"
            assert await _count(db, Job) == 0

    asyncio.run(check())


def test_a_signed_out_caller_gets_nowhere() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            response = await _create(client)

            assert response.status_code == HTTPStatus.UNAUTHORIZED
            assert await _count(db, Job) == 0

    asyncio.run(check())


def test_a_pay_band_that_runs_backwards_names_the_field() -> None:
    """The database refuses it too, but a form needs to know which input to
    highlight, "something is wrong somewhere" is not an error message.

    And the message is the sentence, not pydantic's `"Value error, "` in front of
    it: this string is rendered under the input, where the name of the error
    class is noise a person has to read past.
    """

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await _create(client, salaryMin=3_000_000, salaryMax=2_000_000)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert response.json()["errors"] == [
                {
                    "field": "salaryMax",
                    "message": "must be at least the minimum salary",
                }
            ]
            assert await _count(db, Job) == 0

    asyncio.run(check())


@pytest.mark.parametrize(
    ("overrides", "expected_field"),
    [
        ({"title": ""}, "title"),
        ({"salaryMin": -1}, "salaryMin"),
        ({"salaryMax": 100_000_000}, "salaryMax"),
        ({"salaryMin": "not a number"}, "salaryMin"),
        # ₹90 lakh a month is ₹10.8 crore a year: past the cap only per month.
        ({"salaryPeriod": "MONTH", "salaryMax": 9_000_000}, "salaryMax"),
        ({"salaryPeriod": "WEEK"}, "salaryPeriod"),
        ({"salaryPeriod": None}, "salaryPeriod"),
        ({"workMode": "SOMETIMES"}, "workMode"),
        ({"workMode": None}, "workMode"),
    ],
    ids=[
        "empty title",
        "negative pay",
        "absurd pay",
        "pay not a number",
        "absurd pay a month",
        "unknown pay period",
        "no pay period",
        "unknown work mode",
        "no work mode",
    ],
)
def test_an_invalid_field_is_rejected_and_named(
    overrides: dict[str, Any], expected_field: str
) -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await _create(client, **overrides)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert [error["field"] for error in response.json()["errors"]] == [expected_field]
            assert await _count(db, Job) == 0

    asyncio.run(check())


def test_an_unknown_field_is_rejected_rather_than_ignored() -> None:
    """`status` is the one a client will try, and silently dropping it would
    leave them believing they had published something."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await _create(client, status="OPEN")

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert await _count(db, Job) == 0

    asyncio.run(check())


def test_the_optional_fields_can_be_left_out() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            without = {
                key: value
                for key, value in A_JOB.items()
                if key not in {"experience", "noticePeriod"}
            }

            response = await client.post("/jobs", json=without)

            assert response.status_code == HTTPStatus.CREATED
            assert response.json()["experience"] is None

    asyncio.run(check())


def test_a_job_can_be_read_back_at_the_url_creating_it_gave() -> None:
    """Which is what makes the `Location` header on the 201 worth sending."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            created = await _create(client)

            response = await client.get(created.headers["location"])

            assert response.status_code == HTTPStatus.OK
            assert response.json() == created.json()

    asyncio.run(check())


def test_a_job_that_was_never_created_is_not_found() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await client.get(f"/jobs/{uuid7()}")

            assert response.status_code == HTTPStatus.NOT_FOUND
            assert response.json()["code"] == "NOT_FOUND"

    asyncio.run(check())


def test_a_malformed_id_is_rejected_rather_than_looked_up() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await client.get("/jobs/not-a-uuid")

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_reading_a_job_needs_a_caller_but_not_a_confirmed_address() -> None:
    """The fence is on what a job leads to, money spent, candidates
    contacted, not on looking at one you already own."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            created = await _create(client)

            await client.post("/auth/logout")
            assert (await client.get(created.headers["location"])).status_code == (
                HTTPStatus.UNAUTHORIZED
            )

    asyncio.run(check())


def test_the_right_job_comes_back_when_the_caller_has_several() -> None:
    """With one job each, a lookup that ignored the id and returned the
    caller's only job would pass every other test in this file, it did, when
    the id filter was removed to check."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            first = await _create(client, title="First")
            second = await _create(client, title="Second")

            response = await client.get(second.headers["location"])

            assert response.status_code == HTTPStatus.OK
            assert response.json()["title"] == "Second"
            assert response.json()["id"] != first.json()["id"]

    asyncio.run(check())
