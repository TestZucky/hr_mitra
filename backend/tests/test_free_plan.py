"""The free plan's limits (decided 2026-09-27): openings, and AI phone screens.

The CV limit has its own tests beside the upload (`test_cv_upload.py`). What is
worth protecting here: an opening past the limit is refused with a message
that says so, and archiving one does not free a slot; a candidate past the AI
phone screen limit still reaches the telephonic round but is sent no link; and
a resend does not spend a second call on a candidate who already had one.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.documents import PDF_TYPE
from app.core.ownership import Scope
from app.features.applications.model import Application, ApplicationStatus
from app.features.hr_users.model import HrUser
from app.features.interviews import service as interviews
from tests.database import (
    PHRASE,
    TEST_DATABASE_URL,
    TEST_REDIS_URL,
    Inbox,
    committing_api,
    post_open_job,
    prepare_test_database,
    register_hr,
)

EMAIL = "asha@northwind.test"
A_JOB: dict[str, Any] = {
    "title": "Staff Nurse",
    "description": "ICU staff nurse, BSc Nursing, registered with the state council.",
    "department": "Nursing",
    "location": "Jabalpur, India",
    "salaryMinLpa": "4.00",
    "salaryMaxLpa": "6.00",
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _signed_in(client: AsyncClient, db: AsyncSession) -> UUID:
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
    return hr_user_id


def test_an_opening_past_the_free_plan_is_refused_and_archiving_frees_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FREE_JOB_ALLOWANCE", "2")

    async def check() -> None:
        async with committing_api() as (client, db):
            await _signed_in(client, db)
            first = (await client.post("/jobs", json=A_JOB)).json()["id"]
            assert (await client.post("/jobs", json=A_JOB)).status_code == HTTPStatus.CREATED

            refused = await client.post("/jobs", json=A_JOB)
            assert refused.status_code == HTTPStatus.FORBIDDEN
            assert refused.json()["code"] == "FREE_JOB_LIMIT_REACHED"
            assert "2 openings" in refused.json()["detail"]

            await client.post(f"/jobs/{first}/archive")
            again = await client.post("/jobs", json=A_JOB)
            assert again.json()["code"] == "FREE_JOB_LIMIT_REACHED"

    asyncio.run(check())


async def _two_in_the_telephonic_round(client: AsyncClient, db: AsyncSession) -> list[UUID]:
    job_id = (await post_open_job(client, A_JOB)).json()["id"]
    uploaded = await client.post(
        f"/jobs/{job_id}/applications",
        files=[
            ("files", (name, f"%PDF-1.7 {name}\n%%EOF".encode(), PDF_TYPE))
            for name in ("priya.pdf", "rahul.pdf")
        ],
    )
    ids = [UUID(item["applicationId"]) for item in uploaded.json()["accepted"]]
    db.expire_all()
    for number, application_id in enumerate(ids):
        application = await db.get(Application, application_id)
        assert application is not None
        application.candidate_name = f"Candidate {number}"
        application.candidate_email = f"candidate{number}@example.test"
        application.status = ApplicationStatus.TELEPHONIC_ROUND
    await db.commit()
    return ids


def test_past_the_free_calls_no_link_is_sent_and_a_resend_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The candidate is in the telephonic round either way; the HR calls them."""
    monkeypatch.setenv("FREE_INTERVIEW_ALLOWANCE", "1")
    settings = Settings(
        database_url=TEST_DATABASE_URL, redis_url=TEST_REDIS_URL, free_interview_allowance=1
    )

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id = await _signed_in(client, db)
            called, over = await _two_in_the_telephonic_round(client, db)
            scope = Scope(db, hr_user_id)

            assert await interviews.invite_if_due(db, scope, inbox, settings, called) is not None
            assert await interviews.invite_if_due(db, scope, inbox, settings, over) is None
            await db.commit()
            assert len(inbox.interview_links) == 1

            refused = await client.post(f"/applications/{over}/interview")
            assert refused.status_code == HTTPStatus.FORBIDDEN
            assert refused.json()["code"] == "FREE_INTERVIEWS_USED"

            # A new link for the candidate who already had one costs nothing.
            replaced = await client.post(f"/applications/{called}/interview")
            assert replaced.status_code == HTTPStatus.CREATED

    asyncio.run(check())
