"""`PUT /jobs/{job_id}/jd`, attaching the job description document.

The one thing here that is genuinely security and not bookkeeping: the type is
decided by reading the file. A test that uploads a real PDF proves almost
nothing on its own, so the case that matters is the file **named** `.pdf` that
is not one.

The store is the in-memory fake, so what a request stored can be read back
without the emulator. What the real store does with it is proved against
`fake-gcs-server` in `test_storage.py`, and the type and filename rules
themselves in `test_documents.py`.
"""

import asyncio
import io
import zipfile
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import DOCX_TYPE, PDF_TYPE
from app.core.storage import InMemoryObjectStore
from app.features.audit_logs.model import AuditLog
from app.features.hr_users.model import HrUser
from app.features.jobs.model import Job, JobStatus
from app.features.jobs.service import JD_FOLDER, JD_UPLOADED, MAX_JD_BYTES
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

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

PDF = b"%PDF-1.7\nthe job description\n%%EOF"


def docx() -> bytes:
    """A zip shaped like a Word document. What makes one of these *not* a
    document is `tests/test_documents.py`'s business; here it just has to be
    accepted and stored as the right type."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<content/>")
    return buffer.getvalue()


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


async def _a_job(client: AsyncClient) -> str:
    created = await client.post("/jobs", json=A_JOB)
    assert created.status_code == HTTPStatus.CREATED
    job_id: str = created.json()["id"]
    return job_id


async def _upload(
    client: AsyncClient,
    job_id: str,
    *,
    content: bytes = PDF,
    name: str = "backend-engineer.pdf",
    content_type: str = PDF_TYPE,
) -> Response:
    return await client.put(f"/jobs/{job_id}/jd", files={"file": (name, content, content_type)})


def test_a_pdf_is_stored_and_the_job_points_at_it() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _upload(client, job_id)

            assert response.status_code == HTTPStatus.OK
            assert response.json()["jdFileName"] == "backend-engineer.pdf"

            db.expire_all()
            job = (await db.scalars(select(Job))).one()
            assert job.jd_storage_uri is not None
            assert job.jd_storage_uri.startswith(f"{JD_FOLDER}/")
            stored = store.objects[job.jd_storage_uri]
            assert stored.data == PDF
            assert stored.content_type == PDF_TYPE

    asyncio.run(check())


def test_the_content_decides_the_type_not_what_the_client_called_it() -> None:
    """The reason the type is sniffed at all. An HTML page named `.pdf` and
    announced as a PDF would otherwise be stored as one and handed back, from a
    signed URL on Google's domain, with a type that makes a browser render it.
    """
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _upload(
                client, job_id, content=b"<html><script>alert(1)</script></html>"
            )

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            problem = response.json()
            assert problem["code"] == "UNSUPPORTED_FILE_TYPE"
            assert problem["errors"][0]["field"] == "file"
            assert store.objects == {}

            db.expire_all()
            assert (await db.scalars(select(Job))).one().jd_storage_uri is None

    asyncio.run(check())


def test_a_docx_is_accepted_and_stored_as_one() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _upload(
                client, job_id, content=docx(), name="jd.docx", content_type=DOCX_TYPE
            )

            assert response.status_code == HTTPStatus.OK
            (stored,) = store.objects.values()
            assert stored.content_type == DOCX_TYPE

    asyncio.run(check())


def test_an_empty_file_says_so_rather_than_being_called_the_wrong_type() -> None:
    """Uploading nothing is a likely mistake and deserves its own answer, "not
    a PDF" would send somebody looking for a conversion tool."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _upload(client, job_id, content=b"")

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert response.json()["code"] == "EMPTY_FILE"

    asyncio.run(check())


def test_a_file_over_the_cap_is_refused_and_nothing_is_stored() -> None:
    """The same cap a CV has. A JD is parsed in the API process, so a file past
    it must be turned away before the parser, not after."""

    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _upload(client, job_id, content=PDF + b" " * MAX_JD_BYTES)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert response.json()["code"] == "FILE_TOO_LARGE"
            assert not store.objects

    asyncio.run(check())


def test_another_hrs_job_is_not_found() -> None:
    """404, exactly as for a job that never existed: a 403 here would confirm
    the id is real and turn this into a way to ask which ids exist."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            theirs = await _a_job(client)
            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)

            response = await _upload(client, theirs)

            assert response.status_code == HTTPStatus.NOT_FOUND
            assert store.objects == {}

    asyncio.run(check())


def test_an_unconfirmed_address_cannot_upload() -> None:
    """The other half of what an unproven address must not be able to spend
    (D4). Creating the job needed a confirmed one too, so this cannot be
    provoked through the API today, it is asserted against the service's own
    guard, which T14 relies on for CVs."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            db.expire_all()
            hr_user = (await db.scalars(select(HrUser))).one()
            hr_user.email_verified_at = None
            await db.commit()

            response = await _upload(client, job_id)

            assert response.status_code == HTTPStatus.FORBIDDEN
            assert response.json()["code"] == "EMAIL_NOT_VERIFIED"

    asyncio.run(check())


def test_a_closed_job_refuses_a_new_description() -> None:
    """A closed opening is a record of what happened, not a draft to revise."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            closed = await client.patch(f"/jobs/{job_id}", json={"status": JobStatus.CLOSED})
            assert closed.status_code == HTTPStatus.OK

            response = await _upload(client, job_id)

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "JOB_CLOSED"

    asyncio.run(check())


def test_a_signed_out_caller_gets_nowhere() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await client.post("/auth/logout")

            response = await _upload(client, job_id)

            assert response.status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_uploading_again_replaces_what_the_job_points_at() -> None:
    """`PUT`, so the second request leaves the same job rather than a second
    description. The object it replaces is left in the bucket, deleting it is
    T30's, and an orphan costs a fraction of a cent."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _upload(client, job_id, name="first.pdf")
            db.expire_all()
            first = (await db.scalars(select(Job))).one().jd_storage_uri

            await _upload(client, job_id, content=b"%PDF-1.7 second", name="second.pdf")

            db.expire_all()
            job = (await db.scalars(select(Job))).one()
            assert job.jd_storage_uri != first
            assert job.jd_file_name == "second.pdf"
            assert len(store.objects) == 2

    asyncio.run(check())


def test_the_upload_is_recorded_against_the_job() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            await _upload(client, job_id)

            db.expire_all()
            entry = (await db.scalars(select(AuditLog).where(AuditLog.action == JD_UPLOADED))).one()
            assert entry.entity_type == "job"
            assert str(entry.entity_id) == job_id
            assert entry.ip_address

    asyncio.run(check())


def test_the_object_name_is_never_published() -> None:
    """The bucket's layout is ours. A client gets the name HR uploaded, and the
    file itself from the download endpoint (T09.2c)."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            body = (await _upload(client, job_id)).json()

            assert "jdFileName" in body
            assert not [key for key in body if "storage" in key.lower() or "uri" in key.lower()]

    asyncio.run(check())
