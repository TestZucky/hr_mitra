"""`POST /jobs/{job_id}/applications`, the bulk CV upload.

The main action of the product, so what is worth testing here is what makes a
batch different from a single file: one bad file does not take the other
ninety-nine with it, the same CV sent twice is one application, and a batch that
would go past the free allowance is refused before anything is stored.

The two that are security rather than bookkeeping are the ownership check, the
foreign key only says the job exists, not whose it is, and the type being
decided by reading the file. Both have a test of their own below.

The store is the in-memory fake, so what a request stored can be read back
without the emulator; the type and filename rules themselves are
`test_documents.py`'s.
"""

import asyncio
import io
import zipfile
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import DOCX_TYPE, PDF_TYPE
from app.core.storage import InMemoryObjectStore
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.service import CV_FOLDER, CV_UPLOADED, MAX_CV_BYTES, MAX_CV_FILES
from app.features.audit_logs.model import AuditLog
from app.features.hr_users.model import HrUser
from app.features.jobs.model import JobStatus
from tests.database import PHRASE, committing_api, post_open_job, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"
OTHER_EMAIL = "raj@bluepeak.test"

# What `conftest.py` pins `FREE_CV_ALLOWANCE` to, so the allowance can be
# exhausted in a handful of files rather than twenty-five.
ALLOWANCE = 5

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


def pdf(content: str) -> bytes:
    """A PDF whose bytes differ per candidate, so each one hashes differently,
    which is what stops every file in a batch looking like a duplicate."""
    return f"%PDF-1.7\n{content}\n%%EOF".encode()


def docx() -> bytes:
    """A zip shaped like a Word document. What makes one of these *not* a
    document is `test_documents.py`'s business."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<content/>")
    return buffer.getvalue()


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


async def _a_job(client: AsyncClient) -> str:
    created = await post_open_job(client, A_JOB)
    assert created.status_code == HTTPStatus.CREATED
    job_id: str = created.json()["id"]
    return job_id


async def _upload(
    client: AsyncClient, job_id: str, files: list[tuple[str, bytes, str]]
) -> Response:
    """`files` is `(name, content, content type)` per CV, the shape httpx wants
    for a repeated multipart field."""
    return await client.post(
        f"/jobs/{job_id}/applications",
        files=[("files", (name, content, content_type)) for name, content, content_type in files],
    )


def _a_cv(name: str = "priya.pdf") -> tuple[str, bytes, str]:
    return (name, pdf(name), PDF_TYPE)


def test_a_batch_is_stored_and_one_row_is_written_per_cv() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _upload(
                client,
                job_id,
                [_a_cv("priya.pdf"), _a_cv("rahul.pdf"), ("meera.docx", docx(), DOCX_TYPE)],
            )

            assert response.status_code == HTTPStatus.ACCEPTED
            body = response.json()
            assert body["rejected"] == []
            assert [item["fileName"] for item in body["accepted"]] == [
                "priya.pdf",
                "rahul.pdf",
                "meera.docx",
            ]
            assert [item["index"] for item in body["accepted"]] == [0, 1, 2]
            assert {item["status"] for item in body["accepted"]} == {ApplicationStatus.UPLOADED}

            db.expire_all()
            rows = (await db.scalars(select(Application))).all()
            assert len(rows) == 3
            assert all(row.cv_storage_uri.startswith(f"{CV_FOLDER}/") for row in rows)
            assert all(str(row.job_id) == job_id for row in rows)
            assert {store.objects[row.cv_storage_uri].content_type for row in rows} == {
                PDF_TYPE,
                DOCX_TYPE,
            }

    asyncio.run(check())


def test_one_bad_file_does_not_take_the_rest_of_the_batch_with_it() -> None:
    """The whole reason the per-file outcome is in the body rather than raised.
    An HR who dropped a folder on the page is not going to send the other
    ninety-nine again because one of them was a screenshot."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _upload(
                client,
                job_id,
                [
                    _a_cv("priya.pdf"),
                    ("screenshot.png", b"\x89PNG\r\n\x1a\n and then some", "image/png"),
                    ("empty.pdf", b"", PDF_TYPE),
                    _a_cv("rahul.pdf"),
                ],
            )

            assert response.status_code == HTTPStatus.ACCEPTED
            body = response.json()
            assert [item["index"] for item in body["accepted"]] == [0, 3]
            assert [(item["index"], item["code"]) for item in body["rejected"]] == [
                (1, "UNSUPPORTED_FILE_TYPE"),
                (2, "EMPTY_FILE"),
            ]
            assert body["rejected"][0]["fileName"] == "screenshot.png"

            db.expire_all()
            assert len((await db.scalars(select(Application))).all()) == 2
            # Nothing is stored for a file that was refused.
            assert len(store.objects) == 2

    asyncio.run(check())


def test_the_content_decides_the_type_not_what_the_client_called_it() -> None:
    """The same reason the JD upload sniffs: an HTML page named `.pdf` and
    announced as one would otherwise be stored as a PDF and handed back from a
    signed URL on Google's domain with a type that makes a browser render it."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _upload(
                client,
                job_id,
                [("cv.pdf", b"<html><script>alert(1)</script></html>", PDF_TYPE)],
            )

            assert response.json()["rejected"][0]["code"] == "UNSUPPORTED_FILE_TYPE"
            assert store.objects == {}

    asyncio.run(check())


def test_the_same_cv_twice_in_one_batch_is_one_application() -> None:
    """Two copies of one file in a batch never reach the unique constraint,
    the request catches the second itself, which is what makes the answer a
    line beside that file rather than a failed request."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            body = (
                await _upload(
                    client,
                    job_id,
                    [("priya.pdf", pdf("same"), PDF_TYPE), ("copy.pdf", pdf("same"), PDF_TYPE)],
                )
            ).json()

            assert len(body["accepted"]) == 1
            assert body["rejected"][0]["code"] == "DUPLICATE_FILE"

            db.expire_all()
            assert len((await db.scalars(select(Application))).all()) == 1

    asyncio.run(check())


def test_a_cv_already_sent_to_this_opening_is_reported_not_processed_again() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _upload(client, job_id, [("priya.pdf", pdf("same"), PDF_TYPE)])

            body = (
                await _upload(client, job_id, [("priya-again.pdf", pdf("same"), PDF_TYPE)])
            ).json()

            assert body["accepted"] == []
            assert body["rejected"][0]["code"] == "DUPLICATE_FILE"

            db.expire_all()
            assert len((await db.scalars(select(Application))).all()) == 1

    asyncio.run(check())


def test_the_same_cv_sent_to_two_openings_is_two_applications() -> None:
    """The constraint is scoped to the job, not the HR: one candidate applying
    to two roles is two applications and deserves two screenings."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            first = await _a_job(client)
            second = (await post_open_job(client, {**A_JOB, "title": "Staff Engineer"})).json()[
                "id"
            ]

            await _upload(client, first, [("priya.pdf", pdf("same"), PDF_TYPE)])
            body = (await _upload(client, second, [("priya.pdf", pdf("same"), PDF_TYPE)])).json()

            assert len(body["accepted"]) == 1

    asyncio.run(check())


def test_another_hrs_opening_is_not_found() -> None:
    """The check T10 asked for. The foreign key only says `jobs.id` exists, so
    without it an application lands on somebody else's opening. 404 rather than
    403, exactly as for a job that never existed."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            theirs = await _a_job(client)
            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)

            response = await _upload(client, theirs, [_a_cv()])

            assert response.status_code == HTTPStatus.NOT_FOUND
            assert store.objects == {}
            db.expire_all()
            assert (await db.scalars(select(Application))).all() == []

    asyncio.run(check())


def test_an_opening_that_never_existed_is_not_found() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await _upload(client, str(uuid4()), [_a_cv()])

            assert response.status_code == HTTPStatus.NOT_FOUND

    asyncio.run(check())


def test_an_unconfirmed_address_cannot_upload_cvs() -> None:
    """The other half of what an unproven address must not be able to spend
    (D4, T06.4), the half T06.4 left to this story."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            db.expire_all()
            hr_user = (await db.scalars(select(HrUser))).one()
            hr_user.email_verified_at = None
            await db.commit()

            response = await _upload(client, job_id, [_a_cv()])

            assert response.status_code == HTTPStatus.FORBIDDEN
            assert response.json()["code"] == "EMAIL_NOT_VERIFIED"

    asyncio.run(check())


def test_a_closed_opening_takes_no_more_cvs() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            closed = await client.patch(f"/jobs/{job_id}", json={"status": JobStatus.CLOSED})
            assert closed.status_code == HTTPStatus.OK

            response = await _upload(client, job_id, [_a_cv()])

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "JOB_CLOSED"

    asyncio.run(check())


def test_a_draft_takes_no_cvs_until_it_is_published() -> None:
    """A draft's requirements are the ones nobody has reviewed yet (T36)."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            draft = (await client.post("/jobs", json=A_JOB)).json()["id"]

            response = await _upload(client, draft, [_a_cv()])

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "JOB_DRAFT"
            assert store.objects == {}

    asyncio.run(check())


def test_a_paused_opening_takes_no_cvs_until_it_is_resumed() -> None:
    """Paused is the HR saying the opening is not recruiting right now, so it
    takes no CVs, from its own page or from the jobs list, until resumed."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            paused = await client.patch(f"/jobs/{job_id}", json={"status": JobStatus.HOLD})
            assert paused.status_code == HTTPStatus.OK

            response = await _upload(client, job_id, [_a_cv()])

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "JOB_ON_HOLD"
            assert store.objects == {}

    asyncio.run(check())


def test_a_batch_that_would_go_past_the_free_allowance_is_refused_whole() -> None:
    """Screening the part that fits and stopping is a decision the HR did not
    make and cannot see themselves making (D10). The number left is in the
    message instead, so they can send that many."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with committing_api(object_store=store) as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            filled = await _upload(
                client, job_id, [_a_cv(f"cv-{index}.pdf") for index in range(ALLOWANCE - 1)]
            )
            assert len(filled.json()["accepted"]) == ALLOWANCE - 1

            response = await _upload(client, job_id, [_a_cv("late-1.pdf"), _a_cv("late-2.pdf")])

            assert response.status_code == HTTPStatus.FORBIDDEN
            problem = response.json()
            assert problem["code"] == "FREE_ALLOWANCE_EXHAUSTED"
            # What to do about it, with the numbers, not just that it failed.
            assert problem["detail"] == (
                "You have 1 free CV left and this batch has 2. Remove 1 and upload again."
            )
            # Nothing of the refused batch was stored or written.
            assert len(store.objects) == ALLOWANCE - 1

    asyncio.run(check())


def test_an_hr_with_no_free_cvs_left_is_told_so_plainly() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _upload(client, job_id, [_a_cv(f"cv-{index}.pdf") for index in range(ALLOWANCE)])

            response = await _upload(client, job_id, [_a_cv("late.pdf")])

            assert response.status_code == HTTPStatus.FORBIDDEN
            assert response.json()["detail"] == (
                f"You've used all {ALLOWANCE} free CVs on this account, so these weren't "
                "uploaded. Everything you've already screened is still here."
            )

    asyncio.run(check())


def test_the_allowance_counts_every_opening_of_the_caller_and_nobody_elses() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            first = await _a_job(client)
            second = (await post_open_job(client, {**A_JOB, "title": "Staff Engineer"})).json()[
                "id"
            ]
            await _upload(client, first, [_a_cv(f"a-{index}.pdf") for index in range(ALLOWANCE)])

            refused = await _upload(client, second, [_a_cv("one-more.pdf")])
            assert refused.status_code == HTTPStatus.FORBIDDEN

            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)
            theirs = await _a_job(client)
            accepted = await _upload(client, theirs, [_a_cv("theirs.pdf")])

            assert accepted.status_code == HTTPStatus.ACCEPTED
            assert len(accepted.json()["accepted"]) == 1

    asyncio.run(check())


def test_a_request_with_no_files_says_so() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            # No `files` part at all, which FastAPI refuses for a required
            # field before the service is reached.
            response = await client.post(f"/jobs/{job_id}/applications", files={})

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_more_files_than_one_request_may_carry_are_refused_whole() -> None:
    """The count is checked before a byte is read, so an oversized batch costs
    nothing, and it is refused rather than truncated, for the same reason the
    allowance is."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _upload(
                client,
                job_id,
                [("cv.pdf", b"%PDF-1.7 x", PDF_TYPE)] * (MAX_CV_FILES + 1),
            )

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert response.json()["code"] == "TOO_MANY_FILES"

    asyncio.run(check())


def test_a_cv_over_the_per_file_limit_is_the_only_one_refused() -> None:
    """The request limit can only say the request was too big. This one names
    the file, which is the difference between an HR knowing what to fix and
    sending the whole folder again."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            oversized = b"%PDF-1.7 " + b"x" * MAX_CV_BYTES

            body = (
                await _upload(
                    client, job_id, [("huge.pdf", oversized, PDF_TYPE), _a_cv("priya.pdf")]
                )
            ).json()

            assert [(item["index"], item["code"]) for item in body["rejected"]] == [
                (0, "FILE_TOO_LARGE")
            ]
            assert len(body["accepted"]) == 1

    asyncio.run(check())


def test_every_accepted_cv_is_recorded_against_its_own_application() -> None:
    """One row per CV, not one per request: the trail has to be able to answer
    which candidate's file this HR uploaded, which is what T30's erasure is
    read against."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            body = (await _upload(client, job_id, [_a_cv("priya.pdf"), _a_cv("rahul.pdf")])).json()

            db.expire_all()
            entries = (
                await db.scalars(select(AuditLog).where(AuditLog.action == CV_UPLOADED))
            ).all()
            assert {str(entry.entity_id) for entry in entries} == {
                item["applicationId"] for item in body["accepted"]
            }
            assert all(entry.entity_type == "application" for entry in entries)
            assert all(entry.ip_address for entry in entries)

    asyncio.run(check())


def test_the_object_name_is_never_published() -> None:
    """The bucket's layout is ours, exactly as it is for a job description."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            item = (await _upload(client, job_id, [_a_cv()])).json()["accepted"][0]

            assert not [key for key in item if "storage" in key.lower() or "uri" in key.lower()]

    asyncio.run(check())


def test_a_signed_out_caller_gets_nowhere() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await client.post("/auth/logout")

            response = await _upload(client, job_id, [_a_cv()])

            assert response.status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


async def _upload_without_an_opening(
    client: AsyncClient, files: list[tuple[str, bytes, str]]
) -> Response:
    return await client.post(
        "/applications",
        files=[("files", (name, content, content_type)) for name, content, content_type in files],
    )


def test_cvs_sent_from_the_jobs_list_are_stored_with_no_opening() -> None:
    """T35.1: the worker picks the opening, so the row starts without one, and
    the same file twice is still one CV."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            await _a_job(client)

            first = await _upload_without_an_opening(client, [_a_cv("priya.pdf")])
            again = await _upload_without_an_opening(
                client, [_a_cv("priya.pdf"), _a_cv("rahul.pdf")]
            )

            assert first.status_code == HTTPStatus.ACCEPTED
            assert [item["code"] for item in again.json()["rejected"]] == ["DUPLICATE_FILE"]
            db.expire_all()
            rows = (await db.scalars(select(Application))).all()
            assert len(rows) == 2
            assert all(row.job_id is None for row in rows)

    asyncio.run(check())


def test_cvs_from_the_jobs_list_are_refused_while_no_opening_is_recruiting() -> None:
    """There would be nothing to place any of them in: every CV would be read,
    paid for and filed as matching nothing. Refused before a byte is stored,
    a draft does not count, because it takes no CVs until it is published."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            draft = await client.post("/jobs", json=A_JOB)
            assert draft.status_code == HTTPStatus.CREATED

            response = await _upload_without_an_opening(client, [_a_cv("priya.pdf")])

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "NO_OPEN_JOBS"
            assert (await db.scalars(select(Application))).all() == []

    asyncio.run(check())


def test_cvs_from_the_jobs_list_spend_the_same_allowance() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            await _upload(
                client,
                await _a_job(client),
                [_a_cv(f"a-{index}.pdf") for index in range(ALLOWANCE)],
            )

            refused = await _upload_without_an_opening(client, [_a_cv("one-more.pdf")])

            assert refused.status_code == HTTPStatus.FORBIDDEN

    asyncio.run(check())


def test_the_cvs_with_no_opening_are_listed_for_their_owner_only() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            await _upload(client, await _a_job(client), [_a_cv("in-an-opening.pdf")])
            await _upload_without_an_opening(client, [_a_cv("priya.pdf"), _a_cv("rahul.pdf")])

            listed = (await client.get("/applications?opening=none")).json()

            assert sorted(item["cvFileName"] for item in listed["items"]) == [
                "priya.pdf",
                "rahul.pdf",
            ]
            assert all(item["job"] is None for item in listed["items"])

            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)

            assert (await client.get("/applications?opening=none")).json()["items"] == []

    asyncio.run(check())
