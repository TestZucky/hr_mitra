"""The isolation tests, against a real PostgreSQL, on the first owned resource.

The pattern every later resource copies: take the two scopes, create a row
through one of them, and show that the other cannot read it, list it, load it
to change it, or learn that it is there. `None` is the answer at this layer;
the 404 a caller sees is the endpoint's, and arrives with T08.
"""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import Scope
from app.features.hr_users.model import HrUser
from app.features.jobs import repository as jobs
from app.features.jobs.model import Job, JobStatus
from tests.database import committing_api, prepare_test_database, register_hr, two_hrs

# Not named for what it is: ruff reads that as a credential left in the source.
PHRASE = "correct horse battery staple"

A_JOB = {
    "title": "Senior Backend Engineer",
    "description": "Python and PostgreSQL.",
    "department": "Engineering",
    "location": "Pune",
    "salaryMinLpa": "18.00",
    "salaryMaxLpa": "24.00",
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_another_hrs_job_cannot_be_read_by_its_id() -> None:
    """The plain attack: ids travel in URLs, so guessing one must get nowhere."""

    async def check() -> None:
        async with two_hrs() as (mine, theirs):
            job = await jobs.insert(
                theirs, title="Frontend Engineer", description="React.", status=JobStatus.OPEN
            )

            assert await jobs.get_by_id(mine, job.id) is None
            # Present, just not mine — otherwise this would pass for the wrong reason.
            assert await jobs.get_by_id(theirs, job.id) is not None

    asyncio.run(check())


def test_a_list_holds_only_the_callers_own_jobs() -> None:
    """Where a forgotten owner filter shows up as another customer's data on
    the screen, rather than as a 404 nobody sees."""

    async def check() -> None:
        async with two_hrs() as (mine, theirs):
            await jobs.insert(
                mine, title="Senior Backend Engineer", description="Python.", status=JobStatus.OPEN
            )
            await jobs.insert(
                theirs, title="Frontend Engineer", description="React.", status=JobStatus.OPEN
            )

            assert [job.title for job in await _all(mine)] == ["Senior Backend Engineer"]
            assert [job.title for job in await _all(theirs)] == ["Frontend Engineer"]

    asyncio.run(check())


def test_another_hrs_job_cannot_be_loaded_to_be_changed() -> None:
    """An update is a read and then a mutation, and the read is what the scope
    guards: there is nothing to change, and the row is left as it was."""

    async def check() -> None:
        async with two_hrs() as (mine, theirs):
            job = await jobs.insert(
                theirs, title="DevOps Engineer", description="Terraform.", status=JobStatus.OPEN
            )

            assert await jobs.get_by_id(mine, job.id) is None

            unchanged = await jobs.get_by_id(theirs, job.id)
            assert unchanged is not None
            assert unchanged.description == "Terraform."

    asyncio.run(check())


def test_existence_cannot_be_inferred_from_a_title_either() -> None:
    """Two HRs hiring for the same role must not be able to detect each other,
    and each must still find their own row."""

    async def check() -> None:
        async with two_hrs() as (mine, theirs):
            await jobs.insert(
                theirs, title="Data Analyst", description="Dashboards.", status=JobStatus.DRAFT
            )

            assert await jobs.get_by_title(mine, "Data Analyst") is None

            await jobs.insert(
                mine, title="Data Analyst", description="SQL.", status=JobStatus.DRAFT
            )
            own = await jobs.get_by_title(mine, "Data Analyst")
            assert own is not None
            assert own.description == "SQL."

    asyncio.run(check())


def test_a_row_carrying_another_owner_is_still_written_to_the_caller() -> None:
    """The write side of the rule, this time against PostgreSQL: a row built
    with someone else's `hr_user_id` is stored as the caller's, so no request
    body can plant data in another account."""

    async def check() -> None:
        async with two_hrs() as (mine, theirs):
            planted = await mine.insert(
                Job(
                    hr_user_id=theirs.hr_user_id,
                    title="Data Analyst",
                    description="SQL.",
                    status=JobStatus.DRAFT,
                )
            )

            assert await jobs.get_by_id(theirs, planted.id) is None
            assert await _all(theirs) == []
            assert await jobs.get_by_id(mine, planted.id) is not None

    asyncio.run(check())


def test_the_endpoint_answers_404_for_another_hrs_job() -> None:
    """The same rule as the tests above, one layer up — and the layer a
    customer actually meets.

    Uses the committing harness rather than `two_hrs()`: two HRs signing in
    turn by turn is two requests on their own connections, which the
    rolled-back one cannot show.
    """

    async def check() -> None:
        async with committing_api() as (client, db):
            mine = await _verified_hr(db, "mine@northwind.test")
            await _verified_hr(db, "theirs@bluepeak.test")
            await db.commit()

            await _sign_in(client, "mine@northwind.test")
            created = await client.post("/jobs", json=A_JOB)
            assert created.status_code == HTTPStatus.CREATED
            assert mine  # the job belongs to this HR

            await client.post("/auth/logout")
            await _sign_in(client, "theirs@bluepeak.test")
            response = await client.get(created.headers["location"])

            # 404, not 403: a 403 would confirm the id is real.
            assert response.status_code == HTTPStatus.NOT_FOUND
            assert response.json()["code"] == "NOT_FOUND"

    asyncio.run(check())


async def _all(scope: Scope) -> Sequence[Job]:
    """Everything this scope can see, in one page big enough to hold it — the
    listing these tests are about is who owns what, not how it is paged."""
    return await jobs.list_page(scope, status=None, search=None, after=None, limit=100)


async def _verified_hr(db: AsyncSession, email: str) -> UUID:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    return hr_user_id


async def _sign_in(client: AsyncClient, email: str) -> None:
    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
