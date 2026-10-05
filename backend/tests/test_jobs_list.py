"""`GET /jobs`, the paginated, filtered, searchable list.

A list endpoint is where a missing owner filter becomes another customer's
data on somebody's screen, and where an unbounded query becomes a timeout the
day a customer succeeds. Both are checked here.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.hr_users.model import HrUser
from app.features.jobs.resource import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

A_JOB: dict[str, Any] = {
    "description": "Python and PostgreSQL.",
    "department": "Engineering",
    "location": "Pune",
    "workMode": "HYBRID",
    "salaryPeriod": "YEAR",
    "salaryMin": 1800000,
    "salaryMax": 2400000,
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _verified_hr(db: AsyncSession, email: str) -> None:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)


async def _sign_in(client: AsyncClient, email: str) -> None:
    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


async def _create(client: AsyncClient, title: str, **overrides: Any) -> Response:
    response = await client.post("/jobs", json={**A_JOB, "title": title, **overrides})
    assert response.status_code == HTTPStatus.CREATED
    return response


def test_the_list_holds_the_callers_jobs_newest_first() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(db, "mine@northwind.test")
            await db.commit()
            await _sign_in(client, "mine@northwind.test")
            for title in ("First", "Second", "Third"):
                await _create(client, title)

            page = (await client.get("/jobs")).json()

            # uuid7 sorts by the moment the row was made, so newest first needs
            # no separate ordering column.
            assert [job["title"] for job in page["items"]] == ["Third", "Second", "First"]
            assert page["nextCursor"] is None

    asyncio.run(check())


def test_the_list_never_holds_another_hrs_jobs() -> None:
    """The failure a list endpoint is most likely to have, and the most
    visible one when it does."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(db, "mine@northwind.test")
            await _verified_hr(db, "theirs@bluepeak.test")
            await db.commit()

            await _sign_in(client, "theirs@bluepeak.test")
            await _create(client, "Theirs")
            await client.post("/auth/logout")

            await _sign_in(client, "mine@northwind.test")
            await _create(client, "Mine")
            page = (await client.get("/jobs")).json()

            assert [job["title"] for job in page["items"]] == ["Mine"]

    asyncio.run(check())


def test_a_page_stops_at_the_limit_and_says_where_to_resume() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(db, "mine@northwind.test")
            await db.commit()
            await _sign_in(client, "mine@northwind.test")
            for number in range(5):
                await _create(client, f"Job {number}")

            first = (await client.get("/jobs?limit=2")).json()

            assert [job["title"] for job in first["items"]] == ["Job 4", "Job 3"]
            assert first["nextCursor"] == first["items"][-1]["id"]

            second = (await client.get(f"/jobs?limit=2&cursor={first['nextCursor']}")).json()
            assert [job["title"] for job in second["items"]] == ["Job 2", "Job 1"]

            last = (await client.get(f"/jobs?limit=2&cursor={second['nextCursor']}")).json()
            assert [job["title"] for job in last["items"]] == ["Job 0"]
            # The last page says so, rather than leaving a client to find out
            # by asking for an empty one.
            assert last["nextCursor"] is None

    asyncio.run(check())


def test_a_job_created_mid_read_does_not_shift_the_next_page() -> None:
    """What keyset paging buys over an offset: the page after the cursor is
    the same rows whatever arrives at the top meanwhile."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(db, "mine@northwind.test")
            await db.commit()
            await _sign_in(client, "mine@northwind.test")
            for number in range(4):
                await _create(client, f"Job {number}")

            first = (await client.get("/jobs?limit=2")).json()
            await _create(client, "Arrived later")

            second = (await client.get(f"/jobs?limit=2&cursor={first['nextCursor']}")).json()

            # No repeat of "Job 2", which an offset of 2 would have returned.
            assert [job["title"] for job in second["items"]] == ["Job 1", "Job 0"]

    asyncio.run(check())


def test_the_list_can_be_narrowed_by_status_and_by_title() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(db, "mine@northwind.test")
            await db.commit()
            await _sign_in(client, "mine@northwind.test")
            await _create(client, "Backend Engineer")
            await _create(client, "Product Manager")

            by_title = (await client.get("/jobs?search=engineer")).json()
            assert [job["title"] for job in by_title["items"]] == ["Backend Engineer"]

            # Everything is a draft until something can publish it.
            assert len((await client.get("/jobs?status=DRAFT")).json()["items"]) == 2
            assert (await client.get("/jobs?status=CLOSED")).json()["items"] == []

    asyncio.run(check())


def test_a_search_term_is_not_a_pattern() -> None:
    """`%` in a title is a character somebody typed, not a wildcard."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(db, "mine@northwind.test")
            await db.commit()
            await _sign_in(client, "mine@northwind.test")
            await _create(client, "Engineer, 100% remote")
            await _create(client, "Product Manager")

            assert len((await client.get("/jobs?search=100%25")).json()["items"]) == 1

            literal = (await client.get("/jobs?search=%25")).json()["items"]

            # It matches the title that really contains a percent sign, and
            # only that one. As a wildcard it would have matched both.
            assert [job["title"] for job in literal] == ["Engineer, 100% remote"]

    asyncio.run(check())


@pytest.mark.parametrize(
    "query",
    [f"limit={MAX_PAGE_SIZE + 1}", "limit=0", "limit=-1", "status=SOMETHING", "cursor=not-a-uuid"],
    ids=["over the ceiling", "zero", "negative", "unknown status", "malformed cursor"],
)
def test_a_nonsense_query_is_refused(query: str) -> None:
    """The ceiling especially: without it `?limit=100000` is a way to ask the
    database for everything at once."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(db, "mine@northwind.test")
            await db.commit()
            await _sign_in(client, "mine@northwind.test")

            response = await client.get(f"/jobs?{query}")

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_the_page_size_has_a_default() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(db, "mine@northwind.test")
            await db.commit()
            await _sign_in(client, "mine@northwind.test")
            for number in range(DEFAULT_PAGE_SIZE + 1):
                await _create(client, f"Job {number}")

            page = (await client.get("/jobs")).json()

            assert len(page["items"]) == DEFAULT_PAGE_SIZE
            assert page["nextCursor"] is not None

    asyncio.run(check())


def test_a_signed_out_caller_sees_no_list() -> None:
    async def check() -> None:
        async with committing_api() as (client, _):
            assert (await client.get("/jobs")).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())
