"""`POST /applications/{id}/screening/retry` — screening one CV again (T17.4).

The two things worth protecting are both about what a retry must **not** lose.

**The previous screening is kept.** `cv_screenings` is append-only, so a retry
adds a row beside the old one rather than replacing it — which is what makes
"the model used to say REJECT and now says REVIEW" something an HR can see
rather than something that silently happened. T19 shows that history.

**A verdict the HR made is not erased.** `status` carries both the pipeline's
state and the person's own decision, so resetting a SHORTLISTED row to
UPLOADED would throw away a judgement somebody made. That is refused.

The task is enqueued through `TaskQueue`, which sends after the response — so
in these tests nothing is actually published, and what is asserted is the state
the row is left in for the worker to find.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.service import SCREENING_RETRIED
from app.features.audit_logs.model import AuditLog
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.hr_users.model import HrUser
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


async def _a_screened_cv(
    client: AsyncClient,
    db: AsyncSession,
    hr_user_id: UUID,
    *,
    decision: ScreeningDecision = ScreeningDecision.REJECT,
    status: ApplicationStatus = ApplicationStatus.SCREENED,
) -> UUID:
    """An opening with one CV on it that has already been decided.

    Returns the **id**, not the row. These tests expire the session to read
    what a request wrote, and an expired ORM object refreshes itself on the
    next attribute read — which in async SQLAlchemy is a lazy load with no
    greenlet to run in, and fails with an error about nothing to do with the
    test.

    Written by hand rather than run through the worker: this endpoint is about
    what happens *after* a screening, and driving three model-backed steps to
    arrange one would be testing T17.3 again.
    """
    created = await client.post("/jobs", json=A_JOB)
    assert created.status_code == HTTPStatus.CREATED
    job_id = created.json()["id"]

    uploaded = await client.post(
        f"/jobs/{job_id}/applications",
        files=[("files", ("priya.pdf", b"%PDF-1.7 a CV\n%%EOF", PDF_TYPE))],
    )
    assert uploaded.status_code == HTTPStatus.ACCEPTED
    application_id = UUID(uploaded.json()["accepted"][0]["applicationId"])

    db.expire_all()
    application = await db.get(Application, application_id)
    assert application is not None
    application.status = status
    application.cv_parsed_text = "Priya Sharma, Backend Engineer"
    db.add(
        CvScreening(
            hr_user_id=hr_user_id,
            application_id=application_id,
            decision=decision,
            reason="the first answer",
            created_at=datetime.now(UTC) - timedelta(minutes=5),
        )
    )
    await db.commit()
    return application_id


async def _retry(client: AsyncClient, application_id: UUID | str) -> Response:
    return await client.post(f"/applications/{application_id}/screening/retry")


def test_a_screened_cv_goes_back_in_the_queue() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_cv(client, db, hr_user_id)

            response = await _retry(client, application_id)

            assert response.status_code == HTTPStatus.ACCEPTED
            db.expire_all()
            refreshed = await db.get(Application, application_id)
            assert refreshed is not None
            # UPLOADED, because that is what the task's claim expects
            # (T11.2a): a SCREENED row is not claimable, so a retry that left
            # it alone would queue work the worker correctly refused to do.
            assert refreshed.status == ApplicationStatus.UPLOADED

    asyncio.run(check())


def test_the_previous_screening_is_kept() -> None:
    """`cv_screenings` is append-only. The old decision stays readable beside
    the new one, which is what makes a changed answer something an HR can see
    rather than something that silently happened."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_cv(client, db, hr_user_id)

            await _retry(client, application_id)

            db.expire_all()
            screenings = (await db.scalars(select(CvScreening))).all()
            assert len(screenings) == 1
            assert screenings[0].reason == "the first answer"

    asyncio.run(check())


def test_the_answer_carries_the_decision_that_still_stands() -> None:
    """Until the worker writes a new row, the old one is the decision — which
    is the truth, and what the list would show anyway (T14.2)."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_cv(
                client, db, hr_user_id, decision=ScreeningDecision.REJECT
            )

            body = (await _retry(client, application_id)).json()

            assert body["status"] == ApplicationStatus.UPLOADED
            assert body["decision"] == ScreeningDecision.REJECT

    asyncio.run(check())


def test_a_failed_cv_can_be_retried_and_loses_its_reason() -> None:
    """The button an HR is most likely to press. A reason left by the failure
    this is retrying would otherwise sit on a row that is no longer failed."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_cv(
                client, db, hr_user_id, status=ApplicationStatus.FAILED
            )
            db.expire_all()
            failed = await db.get(Application, application_id)
            assert failed is not None
            failed.failure_reason = "We could not read this CV."
            await db.commit()

            response = await _retry(client, application_id)

            assert response.status_code == HTTPStatus.ACCEPTED
            db.expire_all()
            refreshed = await db.get(Application, application_id)
            assert refreshed is not None
            assert refreshed.status == ApplicationStatus.UPLOADED
            assert refreshed.failure_reason is None

    asyncio.run(check())


def test_a_cv_already_being_screened_is_refused() -> None:
    """Queueing a second task for a CV already in flight pays twice for one
    answer, and the two would race to write it."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_cv(
                client, db, hr_user_id, status=ApplicationStatus.PROCESSING
            )

            response = await _retry(client, application_id)

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "ALREADY_SCREENING"

    asyncio.run(check())


@pytest.mark.parametrize("decided", [ApplicationStatus.SHORTLISTED, ApplicationStatus.REJECTED])
def test_a_candidate_the_hr_has_judged_is_not_screened_again(
    decided: ApplicationStatus,
) -> None:
    """**The verdict is on the same column as the pipeline's state.** Resetting
    it to UPLOADED would throw away a decision a person made, which is a worse
    outcome than refusing. T19.2 owns that verdict; if re-screening after one is
    ever wanted, that is the story to decide how."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_cv(client, db, hr_user_id, status=decided)

            response = await _retry(client, application_id)

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "ALREADY_DECIDED"
            db.expire_all()
            refreshed = await db.get(Application, application_id)
            assert refreshed is not None
            assert refreshed.status == decided

    asyncio.run(check())


def test_another_hrs_application_is_not_found() -> None:
    """404, exactly as for one that never existed: a 403 would confirm the id
    is real and turn this into a way to ask which ones are."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_cv(client, db, hr_user_id)
            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)

            response = await _retry(client, application_id)

            assert response.status_code == HTTPStatus.NOT_FOUND
            db.expire_all()
            refreshed = await db.get(Application, application_id)
            assert refreshed is not None
            assert refreshed.status == ApplicationStatus.SCREENED

    asyncio.run(check())


def test_an_application_that_never_existed_is_not_found() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            assert (await _retry(client, uuid4())).status_code == HTTPStatus.NOT_FOUND

    asyncio.run(check())


def test_an_unconfirmed_address_cannot_spend_a_screening() -> None:
    """Redundant today — uploading the CV needed a confirmed one — but this
    spends a model call, and every other thing that spends is fenced the same
    way (D4)."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_cv(client, db, hr_user_id)
            db.expire_all()
            hr_user = (await db.scalars(select(HrUser))).one()
            hr_user.email_verified_at = None
            await db.commit()

            response = await _retry(client, application_id)

            assert response.status_code == HTTPStatus.FORBIDDEN
            assert response.json()["code"] == "EMAIL_NOT_VERIFIED"

    asyncio.run(check())


def test_the_retry_is_recorded_against_the_application() -> None:
    """Somebody asked for a model call to be spent again, and the trail is what
    answers "who" afterwards."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_cv(client, db, hr_user_id)

            await _retry(client, application_id)

            db.expire_all()
            entry = (
                await db.scalars(select(AuditLog).where(AuditLog.action == SCREENING_RETRIED))
            ).one()
            assert entry.entity_type == "application"
            assert entry.entity_id == application_id
            assert entry.ip_address

    asyncio.run(check())


def test_a_signed_out_caller_gets_nowhere() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            application_id = await _a_screened_cv(client, db, hr_user_id)
            await client.post("/auth/logout")

            assert (await _retry(client, application_id)).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())
