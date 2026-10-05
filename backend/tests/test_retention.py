"""The purge, and the two guarantees it has to make (T30.1).

**What it must remove**: the CV file and the person behind it, once the
retention period has passed, while leaving the HR's record that a screening
happened and what it decided.

**What it must survive**: being interrupted. The file and the row cannot be
removed atomically, so a crash between them has to leave work still to do
rather than a file nothing points at. That is the half worth testing, because
it is the half that is invisible when everything works.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.core.storage import InMemoryObjectStore, StoredObject
from app.features.applications.model import Application
from app.features.applications.screening import REQUEUE_TASK
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.hr_users.model import HrUser
from app.features.interviews.names import GIVE_BACK_TASK, UNSENT_TASK
from app.features.retention import service as retention
from app.features.retention.tasks import PURGE_TASK
from app.features.sessions.model import Session
from app.scheduler import PeriodicJobs
from tests.database import PHRASE, committing_api, post_open_job, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"
RETENTION_DAYS = 180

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


async def _sign_in(client: AsyncClient, db: AsyncSession) -> UUID:
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()

    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
    return hr_user_id


async def _a_screened_candidate(
    client: AsyncClient, db: AsyncSession, hr_user_id: UUID, *, uploaded_days_ago: int
) -> UUID:
    """One application, with a decision on it, created `uploaded_days_ago` ago."""
    created = await post_open_job(client, A_JOB)
    assert created.status_code == HTTPStatus.CREATED

    uploaded = await client.post(
        f"/jobs/{created.json()['id']}/applications",
        files=[("files", ("priya.pdf", b"%PDF-1.7 a CV\n%%EOF", PDF_TYPE))],
    )
    assert uploaded.status_code == HTTPStatus.ACCEPTED
    application_id = UUID(uploaded.json()["accepted"][0]["applicationId"])

    db.expire_all()
    application = await db.get(Application, application_id)
    assert application is not None
    application.created_at = datetime.now(UTC) - timedelta(days=uploaded_days_ago)
    application.candidate_name = "Priya Sharma"
    application.candidate_email = "priya@example.test"
    application.candidate_phone_number = "+91 98765 43210"
    application.cv_parsed_text = "Priya Sharma, Backend Engineer, eight years"
    application.cv_parsed_data = {"name": "Priya Sharma"}
    db.add(
        CvScreening(
            hr_user_id=hr_user_id,
            application_id=application_id,
            decision=ScreeningDecision.REJECT,
            # Verbatim from the CV: the prompt tells the model that evidence is
            # "the words from the CV, copied exactly" (T17.2), so this is the
            # candidate's own sentence about herself living in a second table.
            matched_requirements=[
                {"label": "Python", "evidence": "Priya Sharma, eight years of Python at Acme"}
            ],
            missing_requirements=[{"label": "Kubernetes"}],
            reason="Priya has eight years of Python but has never run Kubernetes.",
        )
    )
    await db.commit()
    return application_id


def test_a_candidate_past_their_time_is_forgotten_and_the_screening_is_not() -> None:
    """The whole decision, in one test: the person goes, the record stays."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_candidate(
                client, db, hr_user_id, uploaded_days_ago=RETENTION_DAYS + 1
            )
            store = InMemoryObjectStore()
            db.expire_all()
            application = await db.get(Application, application_id)
            assert application is not None and application.cv_storage_uri is not None
            store.objects[application.cv_storage_uri] = StoredObject(
                data=b"%PDF-1.7 a CV\n%%EOF", content_type=PDF_TYPE
            )

            purged = await retention.purge(db, store, retention_days=RETENTION_DAYS)
            await db.commit()

            assert purged.candidates == 1
            db.expire_all()
            application = await db.get(Application, application_id)
            assert application is not None
            # The person is gone, file included.
            assert store.objects == {}
            assert application.cv_storage_uri is None
            assert application.candidate_name is None
            assert application.candidate_email is None
            assert application.candidate_phone_number is None
            assert application.cv_parsed_text is None
            assert application.cv_parsed_data is None
            # The record that a screening happened is not.
            assert application.status is not None
            screenings = await db.scalars(
                select(CvScreening).where(CvScreening.application_id == application_id)
            )
            assert [s.decision for s in screenings.all()] == [ScreeningDecision.REJECT]

    asyncio.run(check())


def test_a_candidate_inside_their_time_is_left_alone() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_candidate(
                client, db, hr_user_id, uploaded_days_ago=RETENTION_DAYS - 1
            )

            purged = await retention.purge(db, InMemoryObjectStore(), retention_days=RETENTION_DAYS)
            await db.commit()

            assert purged.candidates == 0
            db.expire_all()
            application = await db.get(Application, application_id)
            assert application is not None
            assert application.candidate_email == "priya@example.test"
            assert application.cv_storage_uri is not None

    asyncio.run(check())


def test_a_purge_interrupted_after_the_file_is_finished_by_the_next_run() -> None:
    """**The crash this is ordered to survive.** The file goes first, so an
    interruption leaves a row still naming an object that is already deleted,
    selected again next time, and finished. The other order would leave a file
    with nothing pointing at it, which nothing would ever find.
    """

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_candidate(
                client, db, hr_user_id, uploaded_days_ago=RETENTION_DAYS + 1
            )

            # The state a crash between the two steps leaves behind: the object
            # is gone, the row still names it and still holds the candidate.
            store = InMemoryObjectStore()
            db.expire_all()
            application = await db.get(Application, application_id)
            assert application is not None
            assert application.cv_storage_uri not in store.objects

            purged = await retention.purge(db, store, retention_days=RETENTION_DAYS)
            await db.commit()

            # Deleting an object that has already gone is a success, so the
            # interrupted row finishes rather than failing forever.
            assert purged.candidates == 1
            db.expire_all()
            application = await db.get(Application, application_id)
            assert application is not None
            assert application.cv_storage_uri is None
            assert application.candidate_email is None

    asyncio.run(check())


def test_running_it_twice_removes_nothing_the_second_time() -> None:
    """A sweep that kept re-finding finished rows would report the same
    candidates every night and do the work again for as long as the row lives."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            await _a_screened_candidate(
                client, db, hr_user_id, uploaded_days_ago=RETENTION_DAYS + 1
            )
            store = InMemoryObjectStore()

            first = await retention.purge(db, store, retention_days=RETENTION_DAYS)
            await db.commit()
            second = await retention.purge(db, store, retention_days=RETENTION_DAYS)
            await db.commit()

            assert (first.candidates, second.candidates) == (1, 0)

    asyncio.run(check())


def test_the_purged_cv_can_no_longer_be_downloaded() -> None:
    """The endpoint must not hand out a signed link to a file that is gone,
    that is a download button that 404s from GCS with nothing to explain it."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_candidate(
                client, db, hr_user_id, uploaded_days_ago=RETENTION_DAYS + 1
            )

            before = await client.get(f"/applications/{application_id}/cv")
            assert before.status_code == HTTPStatus.OK

            await retention.purge(db, InMemoryObjectStore(), retention_days=RETENTION_DAYS)
            await db.commit()

            after = await client.get(f"/applications/{application_id}/cv")
            assert after.status_code == HTTPStatus.NOT_FOUND
            assert after.json()["code"] == "CV_PURGED"

    asyncio.run(check())


def test_expired_sessions_are_deleted_and_live_ones_are_not() -> None:
    """The only thing that bounds `sessions`. It grows by a row per sign-in and
    nothing else has ever removed one."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            db.expire_all()
            live = (await db.scalars(select(Session))).all()
            assert len(live) == 1

            db.add(
                Session(
                    hr_user_id=hr_user_id,
                    token_hash=b"an expired session's token hash, 32B",
                    expires_at=datetime.now(UTC) - timedelta(minutes=1),
                )
            )
            await db.commit()

            purged = await retention.purge(db, InMemoryObjectStore(), retention_days=RETENTION_DAYS)
            await db.commit()

            assert purged.sessions == 1
            db.expire_all()
            remaining = (await db.scalars(select(Session))).all()
            assert [s.id for s in remaining] == [live[0].id]

    asyncio.run(check())


def test_the_scheduler_fires_the_task_the_worker_registers() -> None:
    """**A renamed task with an unrenamed schedule is a job that never runs**,
    and nothing else would say so: the scheduler would kick a name the broker
    does not know, every night, silently.

    The schedule is declared in `app/scheduler.py` rather than as a label on
    the task, because reading labels means loading the worker's broker into the
    scheduler, and building that opens the worker's metrics port. This is what
    pays for that choice.
    """
    scheduled = asyncio.run(PeriodicJobs().get_schedules())

    assert [job.task_name for job in scheduled] == [
        PURGE_TASK,
        REQUEUE_TASK,
        UNSENT_TASK,
        GIVE_BACK_TASK,
    ]
    assert all(job.cron for job in scheduled), "a schedule with no cron never fires"


def test_the_purge_also_forgets_the_cv_the_screening_quoted() -> None:
    """**What T30.1 shipped without.** The evidence behind a decision is the
    CV's own words, copied exactly, and `reason` is a paragraph written about
    the person, both in `cv_screenings`, neither touched by nulling the
    `applications` row beside it. A purge that leaves them has not removed the
    candidate; it has moved them one table over.

    What stays is what the HR needs and nobody else's: the decision, and the
    requirements the *job* asked for.
    """

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_candidate(
                client, db, hr_user_id, uploaded_days_ago=RETENTION_DAYS + 1
            )

            await retention.purge(db, InMemoryObjectStore(), retention_days=RETENTION_DAYS)
            await db.commit()

            db.expire_all()
            screenings = (
                await db.scalars(
                    select(CvScreening).where(CvScreening.application_id == application_id)
                )
            ).all()
            (screening,) = screenings

            left = f"{screening.matched_requirements}{screening.reason}"
            assert "Priya" not in left
            assert "Acme" not in left
            assert screening.matched_requirements == []
            # Kept: the decision, and what the opening asked for, neither says
            # anything about who applied.
            assert screening.decision == ScreeningDecision.REJECT
            assert screening.missing_requirements == [{"label": "Kubernetes"}]

    asyncio.run(check())
