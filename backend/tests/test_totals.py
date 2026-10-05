"""`GET /applications/totals`, an HR's lifetime numbers for their profile."""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.features.applications.model import Application, ApplicationStatus
from app.features.hr_users.model import HrUser
from tests.database import PHRASE, committing_api, post_open_job, prepare_test_database, register_hr

OWNER = "asha@northwind.test"
OTHER_HR = "raj@bluepeak.test"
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
    prepare_test_database()


async def _signed_in(client: Any, db: AsyncSession, email: str) -> UUID:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
    return hr_user_id


def test_the_totals_count_the_callers_openings_and_cvs_only() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _signed_in(client, db, OWNER)
            created = await post_open_job(client, A_JOB)
            await client.post("/jobs", json={**A_JOB, "title": "Draft role"})
            uploaded = await client.post(
                f"/jobs/{created.json()['id']}/applications",
                files=[
                    ("files", ("a.pdf", b"%PDF-1.7 a\n%%EOF", PDF_TYPE)),
                    ("files", ("b.pdf", b"%PDF-1.7 b\n%%EOF", PDF_TYPE)),
                ],
            )
            assert uploaded.status_code == HTTPStatus.ACCEPTED
            first = UUID(uploaded.json()["accepted"][0]["applicationId"])
            db.expire_all()
            application = await db.get(Application, first)
            assert application is not None
            application.status = ApplicationStatus.SHORTLISTED
            await db.commit()

            mine = (await client.get("/applications/totals")).json()
            assert mine == {
                "openings": 2,
                "openOpenings": 1,
                "cvs": 2,
                # A shortlisted candidate has moved on, so reads as a pass.
                "passed": 1,
                "phoneScreens": 0,
                "shortlisted": 1,
            }

            await _signed_in(client, db, OTHER_HR)
            theirs = (await client.get("/applications/totals")).json()
            assert theirs == {
                "openings": 0,
                "openOpenings": 0,
                "cvs": 0,
                "passed": 0,
                "phoneScreens": 0,
                "shortlisted": 0,
            }

    asyncio.run(check())


def test_the_totals_need_a_caller() -> None:
    async def check() -> None:
        async with committing_api() as (client, _):
            assert (await client.get("/applications/totals")).status_code == (
                HTTPStatus.UNAUTHORIZED
            )

    asyncio.run(check())
