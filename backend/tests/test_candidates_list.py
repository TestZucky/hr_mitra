"""`GET /applications`, every candidate, across every opening (T37).

What is worth protecting is what makes this list different from an opening's
own: **it spans openings and says which one each row is in**, "none" is one of
the things it can be narrowed to, and it is still one HR's list and nobody
else's. The filters themselves are the ones `test_applications_filters.py`
covers for an opening's list, shared rather than written twice, so one of
them is checked here, to show they are wired, and not all of them again.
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
from app.features.applications.model import Application
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.hr_users.model import HrUser
from tests.database import (
    PHRASE,
    committing_api,
    post_open_job,
    prepare_test_database,
    register_hr,
)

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


async def _sign_in(client: AsyncClient, db: AsyncSession, *, email: str = EMAIL) -> UUID:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
    return hr_user_id


async def _an_opening(client: AsyncClient, title: str) -> str:
    job_id: str = (await post_open_job(client, {**A_JOB, "title": title})).json()["id"]
    return job_id


def _files(names: list[str]) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("files", (name, f"%PDF-1.7\n{name}\n%%EOF".encode(), PDF_TYPE)) for name in names]


async def _upload(client: AsyncClient, job_id: str | None, names: list[str]) -> dict[str, str]:
    path = f"/jobs/{job_id}/applications" if job_id else "/applications"
    response = await client.post(path, files=_files(names))
    assert response.status_code == HTTPStatus.ACCEPTED
    return {item["fileName"]: item["applicationId"] for item in response.json()["accepted"]}


async def _rows(client: AsyncClient, query: str = "") -> list[dict[str, Any]]:
    response = await client.get(f"/applications{query}")
    assert response.status_code == HTTPStatus.OK, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def test_every_candidate_is_listed_with_the_opening_they_are_in() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            backend = await _an_opening(client, "Senior Backend Engineer")
            devops = await _an_opening(client, "DevOps Engineer")
            await _upload(client, backend, ["priya.pdf"])
            await _upload(client, devops, ["rahul.pdf"])
            await _upload(client, None, ["meera.pdf"])

            rows = await _rows(client)

            # Newest first, across openings, and the one that matched nothing
            # is in the list, saying so.
            assert [(row["cvFileName"], row["job"]) for row in rows] == [
                ("meera.pdf", None),
                ("rahul.pdf", {"id": devops, "title": "DevOps Engineer"}),
                ("priya.pdf", {"id": backend, "title": "Senior Backend Engineer"}),
            ]

    asyncio.run(check())


def test_it_narrows_to_one_opening_or_to_none() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            backend = await _an_opening(client, "Senior Backend Engineer")
            devops = await _an_opening(client, "DevOps Engineer")
            await _upload(client, backend, ["priya.pdf"])
            await _upload(client, devops, ["rahul.pdf"])
            await _upload(client, None, ["meera.pdf"])

            assert [row["cvFileName"] for row in await _rows(client, f"?opening={devops}")] == [
                "rahul.pdf"
            ]
            assert [row["cvFileName"] for row in await _rows(client, "?opening=none")] == [
                "meera.pdf"
            ]

    asyncio.run(check())


def test_the_decision_filter_applies_across_openings() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            ids = {
                **await _upload(client, await _an_opening(client, "Backend"), ["priya.pdf"]),
                **await _upload(client, await _an_opening(client, "DevOps"), ["rahul.pdf"]),
            }
            db.add(
                CvScreening(
                    hr_user_id=hr_user_id,
                    application_id=UUID(ids["rahul.pdf"]),
                    decision=ScreeningDecision.PASS,
                    reason="decided PASS",
                )
            )
            await db.commit()

            assert [row["cvFileName"] for row in await _rows(client, "?decision=PASS")] == [
                "rahul.pdf"
            ]

    asyncio.run(check())


def test_search_finds_a_candidate_by_email_across_openings() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            ids = {
                **await _upload(client, await _an_opening(client, "Backend"), ["priya.pdf"]),
                **await _upload(client, await _an_opening(client, "DevOps"), ["rahul.pdf"]),
            }
            rahul = await db.get(Application, UUID(ids["rahul.pdf"]))
            assert rahul is not None
            rahul.candidate_email = "rahul.verma@example.test"
            await db.commit()

            assert [row["cvFileName"] for row in await _rows(client, "?search=RAHUL.VERMA@")] == [
                "rahul.pdf"
            ]

    asyncio.run(check())


def test_another_hrs_candidates_and_openings_are_out_of_reach() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            theirs = await _an_opening(client, "Senior Backend Engineer")
            await _upload(client, theirs, ["priya.pdf"])
            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)

            assert await _rows(client) == []
            # Asking for their opening by id is a 404, as its own list answers,
            # not an empty page, which would confirm the id is real.
            refused = await client.get(f"/applications?opening={theirs}")
            assert refused.status_code == HTTPStatus.NOT_FOUND
            unknown = await client.get(f"/applications?opening={uuid4()}")
            assert unknown.status_code == HTTPStatus.NOT_FOUND

    asyncio.run(check())


def test_an_opening_that_is_neither_an_id_nor_none_is_refused() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await client.get("/applications?opening=everything")

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())
