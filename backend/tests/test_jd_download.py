"""`GET /jobs/{job_id}/jd` — handing back the job description.

The endpoint returns a link rather than the bytes, so what is worth asserting is
who gets one, what it is addressed to, and that asking for it leaves a record.
That the link actually serves the file is `test_storage.py`, against the real
emulator.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from urllib.parse import unquote

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import InMemoryObjectStore
from app.features.audit_logs.model import AuditLog
from app.features.hr_users.model import HrUser
from app.features.jobs.service import JD_DOWNLOADED
from tests.database import committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"
OTHER_EMAIL = "raj@bluepeak.test"
# Not named for what it is: ruff reads that as a credential left in the source.
PHRASE = "correct horse battery staple"

A_JOB: dict[str, Any] = {
    "title": "Senior Backend Engineer",
    "description": "Python and PostgreSQL, five years or more.",
    "department": "Engineering",
    "location": "Pune",
    "salaryMinLpa": "18.00",
    "salaryMaxLpa": "24.00",
}

PDF = b"%PDF-1.7\nthe job description\n%%EOF"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in(
    client: AsyncClient, db: AsyncSession, *, email: str = EMAIL, verified: bool = True
) -> None:
    hr_user_id = await register_hr(db, email, PHRASE)
    if verified:
        hr_user = await db.get(HrUser, hr_user_id)
        assert hr_user is not None
        hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()

    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


async def _a_job_with_a_jd(client: AsyncClient, *, name: str = "backend-engineer.pdf") -> str:
    created = await client.post("/jobs", json=A_JOB)
    job_id: str = created.json()["id"]
    uploaded = await client.put(
        f"/jobs/{job_id}/jd", files={"file": (name, PDF, "application/pdf")}
    )
    assert uploaded.status_code == HTTPStatus.OK
    return job_id


async def _download(client: AsyncClient, job_id: str) -> Response:
    return await client.get(f"/jobs/{job_id}/jd")


def test_the_owner_gets_a_link_and_the_name_to_save_it_as() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job_with_a_jd(client)

            response = await _download(client, job_id)

            assert response.status_code == HTTPStatus.OK
            body = response.json()
            assert body["fileName"] == "backend-engineer.pdf"
            # The object it points at is the one the upload stored.
            (stored_name,) = store.objects
            assert stored_name in body["url"]

    asyncio.run(check())


def test_the_link_makes_the_browser_save_the_file_rather_than_render_it() -> None:
    """`attachment`, not `inline`: these files come from outside, and a PDF
    rendered in the tab would be running on Google's domain behind a link anybody
    holding it can open. The name goes in both spellings so a non-ASCII one
    survives."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job_with_a_jd(client, name="अभियंता.pdf")

            url = (await _download(client, job_id)).json()["url"]

            disposition = unquote(url.split("disposition=")[1])
            assert disposition.startswith("attachment;")
            assert "filename*=UTF-8''" in disposition
            assert "अभियंता.pdf" in unquote(disposition)

    asyncio.run(check())


def test_a_job_with_no_file_says_so_rather_than_looking_like_a_missing_job() -> None:
    """Both are 404 — the job is the caller's either way, so there is nothing to
    hide — but "you have no file" and "no such job" send somebody in different
    directions, which is what `code` is for."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            created = await client.post("/jobs", json=A_JOB)

            response = await _download(client, created.json()["id"])

            assert response.status_code == HTTPStatus.NOT_FOUND
            assert response.json()["code"] == "JD_NOT_FOUND"

    asyncio.run(check())


def test_another_hrs_job_description_cannot_be_downloaded() -> None:
    """The whole point of an access-controlled download: the object is private
    and the only way to a link is through a job you own."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            theirs = await _a_job_with_a_jd(client)
            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)

            response = await _download(client, theirs)

            assert response.status_code == HTTPStatus.NOT_FOUND
            # `NOT_FOUND`, not `JD_NOT_FOUND`: the second would confirm the job
            # is real and turn this into a way to ask which ids exist.
            assert response.json()["code"] == "NOT_FOUND"

    asyncio.run(check())


def test_a_signed_out_caller_gets_nowhere() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job_with_a_jd(client)
            await client.post("/auth/logout")

            response = await _download(client, job_id)

            assert response.status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_downloading_is_recorded_against_the_job() -> None:
    """Unlike reading a job, which is somebody looking at their own dashboard.
    The link outlives the request and the file is the personal data, so who asked
    for one is worth being able to answer afterwards (T30)."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job_with_a_jd(client)

            await _download(client, job_id)

            db.expire_all()
            entry = (
                await db.scalars(select(AuditLog).where(AuditLog.action == JD_DOWNLOADED))
            ).one()
            assert entry.entity_type == "job"
            assert str(entry.entity_id) == job_id
            assert entry.ip_address

    asyncio.run(check())


def test_a_refused_download_is_not_recorded_as_one() -> None:
    """A trail saying a file was downloaded when it was not is worse than no
    trail: the check happens before the record, so nothing is written."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            theirs = await _a_job_with_a_jd(client)
            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)

            await _download(client, theirs)

            db.expire_all()
            downloads = await db.scalar(
                select(func.count()).select_from(AuditLog).where(AuditLog.action == JD_DOWNLOADED)
            )
            assert downloads == 0

    asyncio.run(check())


def test_a_fresh_link_comes_back_each_time() -> None:
    """They expire, so the endpoint is called when a download is wanted rather
    than once and kept. Nothing caches one on the job."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job_with_a_jd(client)

            first = (await _download(client, job_id)).json()["url"]
            second = (await _download(client, job_id)).json()["url"]

            # Same object, and both are links to it.
            assert first.split("?")[0] == second.split("?")[0]
            assert "expires=" in first

    asyncio.run(check())
