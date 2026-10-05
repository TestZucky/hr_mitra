"""`POST /candidates/erasure`, removing one person from everything (T30.2).

Retention forgets a candidate on a timer and keeps the HR's record. This is the
other thing: somebody asking to be removed, which takes the rows as well.

Three properties are worth protecting. That it removes **everything**, the
applications, the files, and the screenings that quote the CV verbatim. That it
removes **only the caller's**, because an address is not a secret and an HR must
not be able to reach into another's pipeline by knowing one. And that it answers
the **same way when nobody matched**, or the endpoint becomes a way to ask
whether a person has ever applied here.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.core.storage import InMemoryObjectStore, StoredObject
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.service import CANDIDATE_ERASED
from app.features.audit_logs.model import AuditLog
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.hr_users.model import HrUser
from tests.database import PHRASE, committing_api, post_open_job, prepare_test_database, register_hr

OWNER = "asha@northwind.test"
OTHER_HR = "raj@bluepeak.test"
CANDIDATE = "priya@example.test"
PHONE = "+91 98765 43210"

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


async def _verified(db: AsyncSession, email: str) -> UUID:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    return hr_user_id


async def _sign_in(client: AsyncClient, email: str) -> None:
    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


async def _an_application(
    client: AsyncClient,
    db: AsyncSession,
    hr_user_id: UUID,
    *,
    cv: bytes,
    store: InMemoryObjectStore,
) -> UUID:
    """One application for our candidate, with a screening quoting her CV."""
    created = await post_open_job(client, A_JOB)
    assert created.status_code == HTTPStatus.CREATED

    uploaded = await client.post(
        f"/jobs/{created.json()['id']}/applications",
        files=[("files", ("priya.pdf", cv, PDF_TYPE))],
    )
    assert uploaded.status_code == HTTPStatus.ACCEPTED
    application_id = UUID(uploaded.json()["accepted"][0]["applicationId"])

    db.expire_all()
    application = await db.get(Application, application_id)
    assert application is not None
    application.candidate_name = "Priya Sharma"
    application.candidate_email = CANDIDATE
    application.candidate_phone_number = PHONE
    application.cv_parsed_text = "Priya Sharma, Backend Engineer"
    assert application.cv_storage_uri is not None
    store.objects[application.cv_storage_uri] = StoredObject(data=cv, content_type=PDF_TYPE)
    db.add(
        CvScreening(
            hr_user_id=hr_user_id,
            application_id=application_id,
            decision=ScreeningDecision.REJECT,
            matched_requirements=[{"label": "Python", "evidence": "Priya, eight years of Python"}],
            reason="Priya has eight years of Python but has never run Kubernetes.",
        )
    )
    await db.commit()
    return application_id


def test_erasing_a_candidate_takes_their_applications_files_and_screenings() -> None:
    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id = await _verified(db, OWNER)
            await _sign_in(client, OWNER)
            first = await _an_application(
                client, db, hr_user_id, cv=b"%PDF-1.7 one\n%%EOF", store=store
            )
            second = await _an_application(
                client, db, hr_user_id, cv=b"%PDF-1.7 two\n%%EOF", store=store
            )

            response = await client.post("/candidates/erasure", json={"email": CANDIDATE})

            assert response.status_code == HTTPStatus.OK
            assert response.json() == {"applications": 2, "files": 2}
            db.expire_all()
            assert await db.get(Application, first) is None
            assert await db.get(Application, second) is None
            # The screenings quoted the CV; the cascade is what takes them.
            assert await _count(db, CvScreening) == 0
            assert store.objects == {}

    asyncio.run(check())


def test_a_phone_number_finds_them_too() -> None:
    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id = await _verified(db, OWNER)
            await _sign_in(client, OWNER)
            await _an_application(client, db, hr_user_id, cv=b"%PDF-1.7 one\n%%EOF", store=store)

            response = await client.post("/candidates/erasure", json={"phoneNumber": PHONE})

            assert response.json() == {"applications": 1, "files": 1}

    asyncio.run(check())


def test_one_hr_cannot_erase_another_hrs_candidate() -> None:
    """**An address is not a secret.** Without the owner filter this endpoint
    would let anybody delete a competitor's pipeline by knowing who applied."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            owner_id = await _verified(db, OWNER)
            await _verified(db, OTHER_HR)
            await _sign_in(client, OWNER)
            theirs = await _an_application(
                client, db, owner_id, cv=b"%PDF-1.7 one\n%%EOF", store=store
            )

            await _sign_in(client, OTHER_HR)
            response = await client.post("/candidates/erasure", json={"email": CANDIDATE})

            assert response.status_code == HTTPStatus.OK
            assert response.json() == {"applications": 0, "files": 0}
            db.expire_all()
            assert await db.get(Application, theirs) is not None

    asyncio.run(check())


def test_nobody_matching_answers_exactly_as_somebody_matching_does() -> None:
    """Otherwise the endpoint answers "has this person ever applied to you?",
    which is the question it exists to make unanswerable."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified(db, OWNER)
            await _sign_in(client, OWNER)

            response = await client.post(
                "/candidates/erasure", json={"email": "nobody@example.test"}
            )

            assert response.status_code == HTTPStatus.OK
            assert response.json() == {"applications": 0, "files": 0}

    asyncio.run(check())


def test_neither_identifier_is_refused() -> None:
    """ "Erase every application with no address" is not a request anyone
    means to make, and it would match the rows retention has already purged."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified(db, OWNER)
            await _sign_in(client, OWNER)

            response = await client.post("/candidates/erasure", json={})

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_the_trail_records_the_deletion_and_not_the_person() -> None:
    """A record of a deletion that named who it was about would defeat the
    deletion. What is left is one entry per application, carrying an id."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id = await _verified(db, OWNER)
            await _sign_in(client, OWNER)
            application_id = await _an_application(
                client, db, hr_user_id, cv=b"%PDF-1.7 one\n%%EOF", store=store
            )

            await client.post("/candidates/erasure", json={"email": CANDIDATE})

            db.expire_all()
            entries = (
                await db.scalars(select(AuditLog).where(AuditLog.action == CANDIDATE_ERASED))
            ).all()
            assert [entry.entity_id for entry in entries] == [application_id]
            for entry in entries:
                written = f"{entry.metadata_}{entry.entity_type}"
                assert CANDIDATE not in written
                assert "Priya" not in written

    asyncio.run(check())


def test_the_delete_button_takes_one_application_and_leaves_their_others() -> None:
    """The HR deletes the candidate they are looking at. The same person in
    another opening stays: erasing them everywhere is `/candidates/erasure`."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id = await _verified(db, OWNER)
            await _sign_in(client, OWNER)
            first = await _an_application(
                client, db, hr_user_id, cv=b"%PDF-1.7 one\n%%EOF", store=store
            )
            second = await _an_application(
                client, db, hr_user_id, cv=b"%PDF-1.7 two\n%%EOF", store=store
            )
            await _screened(db, first)

            response = await client.delete(f"/applications/{first}")

            assert response.status_code == HTTPStatus.NO_CONTENT
            db.expire_all()
            assert await db.get(Application, first) is None
            assert await db.get(Application, second) is not None
            assert len(store.objects) == 1
            entries = (
                await db.scalars(select(AuditLog).where(AuditLog.action == CANDIDATE_ERASED))
            ).all()
            assert [entry.entity_id for entry in entries] == [first]

    asyncio.run(check())


def test_a_cv_still_being_screened_cannot_be_deleted() -> None:
    """The worker holding it would come back to a row that is gone."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id = await _verified(db, OWNER)
            await _sign_in(client, OWNER)
            application_id = await _an_application(
                client, db, hr_user_id, cv=b"%PDF-1.7 one\n%%EOF", store=store
            )

            response = await client.delete(f"/applications/{application_id}")

            assert response.status_code == HTTPStatus.CONFLICT
            db.expire_all()
            assert await db.get(Application, application_id) is not None

    asyncio.run(check())


def test_one_hr_cannot_delete_another_hrs_application() -> None:
    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            owner_id = await _verified(db, OWNER)
            await _verified(db, OTHER_HR)
            await _sign_in(client, OWNER)
            theirs = await _an_application(
                client, db, owner_id, cv=b"%PDF-1.7 one\n%%EOF", store=store
            )
            await _screened(db, theirs)

            await _sign_in(client, OTHER_HR)
            response = await client.delete(f"/applications/{theirs}")

            assert response.status_code == HTTPStatus.NOT_FOUND
            db.expire_all()
            assert await db.get(Application, theirs) is not None

    asyncio.run(check())


async def _screened(db: AsyncSession, application_id: UUID) -> None:
    application = await db.get(Application, application_id)
    assert application is not None
    application.status = ApplicationStatus.SCREENED
    await db.commit()


async def _count(db: AsyncSession, model: type[CvScreening]) -> int:
    db.expire_all()
    return (await db.scalars(select(func.count()).select_from(model))).one()
