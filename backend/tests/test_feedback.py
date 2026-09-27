"""Reports, ratings and the contact form (`/feedback`).

What is worth protecting: a report can only name the caller's own rows, the
rating is asked once per milestone and "not now" is an answer, what is said
reaches the inbox when one is set and only the database when none is, and the
contact form's address cannot smuggle a header into that email.
"""

import asyncio
from http import HTTPStatus
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import Scope
from app.features.applications.model import Application, ApplicationStatus
from app.features.feedback.model import Feedback
from app.features.jobs.model import Job, JobStatus
from tests.database import PHRASE, Inbox, api, prepare_test_database, register_hr, sign_in

MINE = "asha@northwind.test"
THEIRS = "rahul@bluepeak.test"
INBOX = "owner@hrmitra.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _opening(db: AsyncSession, hr_user_id: UUID) -> UUID:
    job = await Scope(db, hr_user_id).insert(
        Job(title="Backend engineer", description="Python.", status=JobStatus.OPEN)
    )
    return job.id


async def _cvs(db: AsyncSession, hr_user_id: UUID, job_id: UUID, count: int) -> list[UUID]:
    scope = Scope(db, hr_user_id)
    ids = []
    for index in range(count):
        application = await scope.insert(
            Application(
                job_id=job_id,
                cv_file_name=f"cv-{index}.pdf",
                cv_content_hash=f"{hr_user_id}-{index}",
                status=ApplicationStatus.SCREENED,
            )
        )
        ids.append(application.id)
    return ids


def test_a_report_is_kept_and_emailed_to_the_inbox_replying_to_the_hr() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, feedback_inbox=INBOX) as (client, db):
            me = await register_hr(db, MINE, PHRASE)
            job_id = await _opening(db, me)
            (application_id,) = await _cvs(db, me, job_id, 1)
            await sign_in(client, inbox, MINE)

            response = await client.post(
                "/feedback/reports",
                json={
                    "topic": "CV_SCREENING",
                    "subjectId": str(application_id),
                    "reason": "The match is wrong",
                    "message": "Five years of Python, marked as none.",
                    "page": f"/applications/{application_id}",
                },
            )

            assert response.status_code == HTTPStatus.NO_CONTENT, response.text
            kept = (await db.scalars(select(Feedback))).one()
            assert (kept.kind, kept.topic, kept.subject_id) == (
                "REPORT",
                "CV_SCREENING",
                application_id,
            )
            (to, subject, text, reply_to) = inbox.feedback[-1]
            assert (to, reply_to) == (INBOX, MINE)
            assert "Report: CV screening" in subject
            assert "Five years of Python" in text

    asyncio.run(check())


def test_a_report_cannot_name_another_hrs_application() -> None:
    """404, as for one that never existed, and nothing is kept."""

    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, feedback_inbox=INBOX) as (client, db):
            await register_hr(db, MINE, PHRASE)
            them = await register_hr(db, THEIRS, PHRASE)
            (theirs,) = await _cvs(db, them, await _opening(db, them), 1)
            await sign_in(client, inbox, MINE)

            response = await client.post(
                "/feedback/reports",
                json={"topic": "CV_SCREENING", "subjectId": str(theirs), "reason": "Wrong"},
            )

            assert response.status_code == HTTPStatus.NOT_FOUND
            assert (await db.scalars(select(Feedback))).first() is None
            assert inbox.feedback == []

    asyncio.run(check())


def test_a_report_with_nothing_said_is_refused() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox) as (client, db):
            await register_hr(db, MINE, PHRASE)
            await sign_in(client, inbox, MINE)

            response = await client.post("/feedback/reports", json={"topic": "GENERAL"})

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_without_an_inbox_a_report_is_kept_and_nothing_is_sent() -> None:
    """Local: `FEEDBACK_INBOX` is unset, so the row is the whole record."""

    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox) as (client, db):
            await register_hr(db, MINE, PHRASE)
            await sign_in(client, inbox, MINE)

            response = await client.post(
                "/feedback/reports", json={"topic": "GENERAL", "message": "Slow today."}
            )

            assert response.status_code == HTTPStatus.NO_CONTENT
            assert (await db.scalars(select(Feedback))).one().message == "Slow today."
            assert inbox.feedback == []

    asyncio.run(check())


def test_the_rating_is_asked_once_per_milestone_and_not_now_is_an_answer() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, feedback_inbox=INBOX) as (client, db):
            me = await register_hr(db, MINE, PHRASE)
            job_id = await _opening(db, me)
            await sign_in(client, inbox, MINE)

            # No CV yet, nothing to rate.
            assert (await client.get("/feedback/rating-prompt")).json() == {"milestone": None}

            await _cvs(db, me, job_id, 1)
            assert (await client.get("/feedback/rating-prompt")).json() == {"milestone": 1}

            dismissed = await client.post(
                "/feedback/ratings", json={"milestone": 1, "rating": None}
            )
            assert dismissed.status_code == HTTPStatus.NO_CONTENT
            assert (await client.get("/feedback/rating-prompt")).json() == {"milestone": None}
            # A dismissal is not worth an email.
            assert inbox.feedback == []

    asyncio.run(check())


def test_a_rating_is_emailed_and_a_second_one_for_the_same_milestone_is_ignored() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, feedback_inbox=INBOX) as (client, db):
            me = await register_hr(db, MINE, PHRASE)
            await _cvs(db, me, await _opening(db, me), 1)
            await sign_in(client, inbox, MINE)

            for _ in range(2):
                response = await client.post(
                    "/feedback/ratings", json={"milestone": 1, "rating": 5}
                )
                assert response.status_code == HTTPStatus.NO_CONTENT

            assert len((await db.scalars(select(Feedback))).all()) == 1
            assert len(inbox.feedback) == 1
            assert "Rating: Very happy" in inbox.feedback[0][1]

    asyncio.run(check())


def test_the_contact_form_takes_anybody_and_replies_to_the_address_given() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, feedback_inbox=INBOX) as (client, db):
            response = await client.post(
                "/feedback/contact",
                json={
                    "topic": "COMPLAINT",
                    "name": "Meera",
                    "email": "meera@example.test",
                    "message": "I was charged twice.",
                },
            )

            assert response.status_code == HTTPStatus.ACCEPTED, response.text
            kept = (await db.scalars(select(Feedback))).one()
            assert (kept.kind, kept.hr_user_id, kept.contact_email) == (
                "CONTACT",
                None,
                "meera@example.test",
            )
            assert inbox.feedback[-1][3] == "meera@example.test"

    asyncio.run(check())


def test_an_address_with_a_line_break_is_refused() -> None:
    """It becomes the email's `Reply-To`, and a line break there is a new header."""

    async def check() -> None:
        async with api() as (client, _):
            response = await client.post(
                "/feedback/contact",
                json={
                    "topic": "GENERAL",
                    "email": "a@b.test\nBcc: everyone@example.test",
                    "message": "Hi",
                },
            )

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_the_contact_form_is_limited_per_address() -> None:
    async def check() -> None:
        async with api() as (client, _):
            answers = [
                (
                    await client.post(
                        "/feedback/contact", json={"topic": "GENERAL", "message": "Hello"}
                    )
                ).status_code
                for _ in range(6)
            ]

            assert answers[:5] == [HTTPStatus.ACCEPTED] * 5
            assert answers[5] == HTTPStatus.TOO_MANY_REQUESTS

    asyncio.run(check())
