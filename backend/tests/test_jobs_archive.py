"""`POST /jobs/{job_id}/archive` and `/restore`, putting an opening away.

This is the product's answer to "delete this job", and the whole reason it is an
answer rather than a refusal is that **nothing is destroyed**: the CVs sent to
the opening, their screenings and their files stay exactly where they are, and
the opening comes back whole. The first test below is that promise; the rest are
the ones that make it safe to offer, an archived job leaves the list, takes no
more changes and no more CVs, and archiving twice is not two events in the HR's
own history.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.core.storage import InMemoryObjectStore
from app.features.audit_logs.model import AuditLog
from app.features.hr_users.model import HrUser
from app.features.jobs.model import Job, JobStatus
from app.features.jobs.service import JOB_ARCHIVED, JOB_RESTORED
from tests.database import PHRASE, committing_api, post_open_job, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"
OTHER_EMAIL = "raj@bluepeak.test"

A_JOB: dict[str, Any] = {
    "title": "Senior Backend Engineer",
    "description": "Python and PostgreSQL, five years or more.",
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


async def _sign_in(client: AsyncClient, db: AsyncSession, *, email: str = EMAIL) -> None:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


async def _a_job(client: AsyncClient, **overrides: Any) -> str:
    created = await post_open_job(client, {**A_JOB, **overrides})
    assert created.status_code == HTTPStatus.CREATED
    job_id: str = created.json()["id"]
    return job_id


async def _archive(client: AsyncClient, job_id: str) -> Response:
    return await client.post(f"/jobs/{job_id}/archive")


async def _titles(client: AsyncClient, *, archived: bool = False) -> list[str]:
    listed = await client.get("/jobs", params={"archived": archived})
    assert listed.status_code == HTTPStatus.OK
    return [job["title"] for job in listed.json()["items"]]


async def _actions(db: AsyncSession) -> list[str]:
    db.expire_all()  # written by another connection since this one last looked
    return [
        entry.action for entry in (await db.scalars(select(AuditLog).order_by(AuditLog.id))).all()
    ]


def test_an_archived_opening_keeps_its_candidates_and_gets_them_back() -> None:
    """**The promise the confirmation makes.** `applications.job_id` is
    `ON DELETE RESTRICT` so that tidying a list can never destroy the CVs sent
    to it; archiving is how "delete this job" is offered without breaking that,
    and it is only honest if the candidates are still there afterwards."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await client.post(
                f"/jobs/{job_id}/applications",
                files=[("files", ("priya.pdf", b"%PDF-1.7\npriya\n%%EOF", PDF_TYPE))],
            )
            assert uploaded.status_code == HTTPStatus.ACCEPTED

            assert (await _archive(client, job_id)).status_code == HTTPStatus.OK
            restored = await client.post(f"/jobs/{job_id}/restore")

            assert restored.status_code == HTTPStatus.OK
            assert restored.json()["archivedAt"] is None
            candidates = await client.get(f"/jobs/{job_id}/applications")
            assert [item["cvFileName"] for item in candidates.json()["items"]] == ["priya.pdf"]

    asyncio.run(check())


def test_an_archived_opening_leaves_the_list_for_the_archive() -> None:
    """Two lists, never a mix: the openings in play, and the ones put away."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            await _a_job(client, title="Data Analyst")
            job_id = await _a_job(client, title="Senior Backend Engineer")

            archived = await _archive(client, job_id)

            assert archived.status_code == HTTPStatus.OK
            assert archived.json()["archivedAt"] is not None
            assert await _titles(client) == ["Data Analyst"]
            assert await _titles(client, archived=True) == ["Senior Backend Engineer"]

    asyncio.run(check())


def test_restoring_puts_it_back_where_it_was() -> None:
    """Including its status: a closed opening comes back closed, because
    archiving is about the HR's screen and closing is about the hiring."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await client.patch(f"/jobs/{job_id}", json={"status": JobStatus.CLOSED})
            await _archive(client, job_id)

            restored = await client.post(f"/jobs/{job_id}/restore")

            assert restored.status_code == HTTPStatus.OK
            assert restored.json()["status"] == JobStatus.CLOSED
            assert await _titles(client) == [A_JOB["title"]]
            assert await _titles(client, archived=True) == []

    asyncio.run(check())


def test_an_archived_opening_takes_no_more_changes() -> None:
    """And says which kind of "no" it is. An HR told "this job is closed" about
    one they archived a minute ago goes looking for the wrong thing."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _archive(client, job_id)

            response = await client.patch(f"/jobs/{job_id}", json={"title": "Staff Engineer"})

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "JOB_ARCHIVED"
            assert (await client.get(f"/jobs/{job_id}")).json()["title"] == A_JOB["title"]

    asyncio.run(check())


def test_an_archived_opening_takes_no_more_cvs() -> None:
    """Otherwise a batch sent to an archived opening spends the free allowance
    on a job the HR cannot see."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _archive(client, job_id)

            response = await client.post(
                f"/jobs/{job_id}/applications",
                files=[("files", ("priya.pdf", b"%PDF-1.7\npriya\n%%EOF", PDF_TYPE))],
            )

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "JOB_ARCHIVED"

    asyncio.run(check())


def test_archiving_twice_is_one_event() -> None:
    """A second click, or a retry of a request whose answer was lost, should not
    put a second line in the HR's own history saying they did it twice."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            first = await _archive(client, job_id)
            second = await _archive(client, job_id)

            assert second.status_code == HTTPStatus.OK
            assert second.json()["archivedAt"] == first.json()["archivedAt"]
            assert await _actions(db) == [
                "auth.signed_in",
                "job.created",
                # `_a_job` publishes, so the opening can take the CVs other
                # tests here send it (T36).
                "job.published",
                JOB_ARCHIVED,
            ]

    asyncio.run(check())


def test_restoring_one_that_is_not_archived_changes_nothing() -> None:
    """The other half of the same rule, and what keeps a stale tab from writing
    an event nobody caused."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await client.post(f"/jobs/{job_id}/restore")

            assert response.status_code == HTTPStatus.OK
            assert response.json()["archivedAt"] is None
            assert JOB_RESTORED not in await _actions(db)

    asyncio.run(check())


def test_archiving_somebody_elses_opening_is_a_404() -> None:
    """The same answer a job that never existed gets, so guessing an id cannot
    be used to find out which ones are real, and so one HR cannot make another
    HR's opening disappear from their list."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            theirs = await _a_job(client)
            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)

            response = await _archive(client, theirs)

            assert response.status_code == HTTPStatus.NOT_FOUND
            # Read from the table rather than through the API: the only session
            # that could ask for this job is the one that was just signed out.
            db.expire_all()
            still_theirs = await db.get(Job, UUID(theirs))
            assert still_theirs is not None
            assert still_theirs.archived_at is None

    asyncio.run(check())
