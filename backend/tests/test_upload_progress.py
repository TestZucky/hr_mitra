"""`GET /applications/progress`, how far one uploaded batch has got.

What the upload card's spinner polls. Worth a test: done counts every CV the
worker has finished with, whatever the outcome, and another HR's ids are never
counted, so the answer says nothing about their rows.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.features.applications.model import Application, ApplicationStatus
from app.features.hr_users.model import HrUser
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


async def _sign_in(client: AsyncClient, db: AsyncSession, email: str) -> None:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


async def _upload(client: AsyncClient, names: list[str]) -> list[str]:
    created = await post_open_job(client, A_JOB)
    assert created.status_code == HTTPStatus.CREATED
    response = await client.post(
        f"/jobs/{created.json()['id']}/applications",
        files=[("files", (name, f"%PDF-1.7\n{name}\n%%EOF".encode(), PDF_TYPE)) for name in names],
    )
    assert response.status_code == HTTPStatus.ACCEPTED
    return [item["applicationId"] for item in response.json()["accepted"]]


async def _set_status(db: AsyncSession, application_id: str, status: ApplicationStatus) -> None:
    application = await db.get(Application, UUID(application_id))
    assert application is not None
    application.status = status
    await db.commit()


async def _progress(client: AsyncClient, ids: list[str]) -> dict[str, Any]:
    response = await client.get("/applications/progress", params={"ids": ids})
    assert response.status_code == HTTPStatus.OK
    body: dict[str, Any] = response.json()
    return body


def test_done_counts_every_cv_the_worker_has_finished_with() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db, EMAIL)
            ids = await _upload(client, ["a.pdf", "b.pdf", "c.pdf", "d.pdf", "e.pdf"])

            assert await _progress(client, ids) == {"total": 5, "done": 0}

            await _set_status(db, ids[0], ApplicationStatus.PROCESSING)
            await _set_status(db, ids[1], ApplicationStatus.SCREENED)
            await _set_status(db, ids[2], ApplicationStatus.FAILED)
            await _set_status(db, ids[3], ApplicationStatus.NOT_A_CV)

            assert await _progress(client, ids) == {"total": 5, "done": 3}

    asyncio.run(check())


def test_another_hrs_cvs_are_not_counted() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db, OTHER_EMAIL)
            theirs = await _upload(client, ["theirs.pdf"])
            await client.post("/auth/logout")

            await _sign_in(client, db, EMAIL)
            mine = await _upload(client, ["mine.pdf"])

            assert await _progress(client, [*mine, *theirs, str(uuid4())]) == {
                "total": 1,
                "done": 0,
            }

    asyncio.run(check())


def test_more_ids_than_one_batch_is_refused() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db, EMAIL)

            response = await client.get(
                "/applications/progress", params={"ids": [str(uuid4()) for _ in range(101)]}
            )

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())
