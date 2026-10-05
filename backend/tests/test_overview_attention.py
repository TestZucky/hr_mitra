"""`GET /applications/attention`, and the interview filter on the candidates list.

What is worth protecting: **each count is exact and is the size of the list
its card links to**, and the interview piles mean what the HR reads them as.
An UNSURE call waits for the HR only until they move the candidate or send a
new link, an expired link is one that ran out before a completed call, and a
candidate with no AI call is one in the round who was never sent a link.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.features.applications.model import Application, ApplicationStatus
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.hr_users.model import HrUser
from app.features.interviews.model import Interview, InterviewResult, InterviewStatus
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
    "title": "Content Writer",
    "description": "Long-form writing for a B2B audience.",
    "department": "Marketing",
    "location": "Mumbai",
    "workMode": "HYBRID",
    "salaryPeriod": "YEAR",
    "salaryMin": 600000,
    "salaryMax": 1000000,
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    prepare_test_database()


async def _sign_in(client: AsyncClient, db: AsyncSession, email: str = EMAIL) -> UUID:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
    return hr_user_id


async def _candidates(client: AsyncClient, names: list[str]) -> dict[str, UUID]:
    job_id = (await post_open_job(client, A_JOB)).json()["id"]
    uploaded = await client.post(
        f"/jobs/{job_id}/applications",
        files=[("files", (name, f"%PDF-1.7\n{name}\n%%EOF".encode(), PDF_TYPE)) for name in names],
    )
    assert uploaded.status_code == HTTPStatus.ACCEPTED
    return {item["fileName"]: UUID(item["applicationId"]) for item in uploaded.json()["accepted"]}


def _interview(
    hr_user_id: UUID,
    application_id: UUID,
    status: InterviewStatus,
    *,
    result: InterviewResult | None = None,
    expires_in: timedelta = timedelta(days=3),
) -> Interview:
    return Interview(
        hr_user_id=hr_user_id,
        application_id=application_id,
        status=status,
        result=result,
        token_hash=uuid4().hex,
        expires_at=datetime.now(UTC) + expires_in,
        questions=["Tell me about SEO."],
    )


async def _files(client: AsyncClient, query: str) -> list[str]:
    response = await client.get(f"/applications{query}")
    assert response.status_code == HTTPStatus.OK, response.text
    return sorted(row["cvFileName"] for row in response.json()["items"])


def test_each_pile_is_counted_exactly_and_matches_its_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Six CVs, one past the allowance the tests run under.
    monkeypatch.setenv("FREE_CV_ALLOWANCE", "10")

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            ids = await _candidates(
                client,
                [
                    "review.pdf",
                    "unsure.pdf",
                    "unsure-resent.pdf",
                    "unsure-decided.pdf",
                    "expired.pdf",
                    "no-link.pdf",
                ],
            )
            db.expire_all()
            statuses = {
                "review.pdf": ApplicationStatus.SCREENED,
                "unsure.pdf": ApplicationStatus.TELEPHONIC_ROUND,
                "unsure-resent.pdf": ApplicationStatus.TELEPHONIC_ROUND,
                # The HR moved them on after the UNSURE call: decided.
                "unsure-decided.pdf": ApplicationStatus.SHORTLISTED,
                "expired.pdf": ApplicationStatus.TELEPHONIC_ROUND,
                # In the round with no link ever sent: the free calls ran out.
                "no-link.pdf": ApplicationStatus.TELEPHONIC_ROUND,
            }
            for name, status in statuses.items():
                application = await db.get(Application, ids[name])
                assert application is not None
                application.status = status
            unsure = InterviewStatus.COMPLETED
            db.add_all(
                [
                    CvScreening(
                        hr_user_id=hr_user_id,
                        application_id=ids["review.pdf"],
                        decision=ScreeningDecision.REVIEW,
                        reason="decided REVIEW",
                    ),
                    _interview(
                        hr_user_id, ids["unsure.pdf"], unsure, result=InterviewResult.UNSURE
                    ),
                    _interview(
                        hr_user_id,
                        ids["unsure-resent.pdf"],
                        unsure,
                        result=InterviewResult.UNSURE,
                    ),
                    # A new link after the UNSURE call: waiting on the candidate again.
                    _interview(hr_user_id, ids["unsure-resent.pdf"], InterviewStatus.INVITED),
                    _interview(
                        hr_user_id,
                        ids["unsure-decided.pdf"],
                        unsure,
                        result=InterviewResult.UNSURE,
                    ),
                    _interview(
                        hr_user_id,
                        ids["expired.pdf"],
                        InterviewStatus.INVITED,
                        expires_in=timedelta(hours=-1),
                    ),
                ]
            )
            await db.commit()

            response = await client.get("/applications/attention")
            assert response.status_code == HTTPStatus.OK, response.text
            assert response.json() == {
                "toReview": 1,
                "interviewsToDecide": 1,
                "expiredInterviews": 1,
                "noAiCall": 1,
                "shortlisted": 1,
                "unreadable": 0,
            }

            assert await _files(client, "?interview=UNSURE") == ["unsure.pdf"]
            assert await _files(client, "?interview=EXPIRED") == ["expired.pdf"]
            assert await _files(client, "?interview=NO_LINK") == ["no-link.pdf"]

            # Another HR's counts are their own.
            await client.post("/auth/logout")
            await _sign_in(client, db, OTHER_EMAIL)
            response = await client.get("/applications/attention")
            assert set(response.json().values()) == {0}

    asyncio.run(check())


def test_closed_and_archived_openings_wait_on_nobody(monkeypatch: pytest.MonkeyPatch) -> None:
    # An opening's shortlist is done with once it is closed or archived; one on
    # hold is only paused, so its candidates still count.
    monkeypatch.setenv("FREE_CV_ALLOWANCE", "10")

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            ids = {
                **await _candidates(client, ["open.pdf"]),
                **await _candidates(client, ["held.pdf"]),
                **await _candidates(client, ["closed.pdf"]),
                **await _candidates(client, ["archived.pdf"]),
            }
            db.expire_all()
            jobs: dict[str, UUID] = {}
            for name, application_id in ids.items():
                application = await db.get(Application, application_id)
                assert application is not None and application.job_id is not None
                application.status = ApplicationStatus.SHORTLISTED
                jobs[name] = application.job_id
            await db.commit()

            for name, status in (("held.pdf", "HOLD"), ("closed.pdf", "CLOSED")):
                moved = await client.patch(f"/jobs/{jobs[name]}", json={"status": status})
                assert moved.status_code == HTTPStatus.OK, moved.text
            archived = await client.post(f"/jobs/{jobs['archived.pdf']}/archive")
            assert archived.status_code == HTTPStatus.OK, archived.text

            response = await client.get("/applications/attention")
            assert response.json()["shortlisted"] == 2
            assert await _files(client, "?status=SHORTLISTED&active=true") == [
                "held.pdf",
                "open.pdf",
            ]
            # Without it the list is every opening's, as before.
            assert len(await _files(client, "?status=SHORTLISTED")) == 4

    asyncio.run(check())


def test_a_pile_marked_done_stops_counting_until_someone_new_arrives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FREE_CV_ALLOWANCE", "10")

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db, OTHER_EMAIL)
            theirs = await _candidates(client, ["theirs.pdf"])
            await client.post("/auth/logout")
            await _sign_in(client, db)
            ids = await _candidates(client, ["first.pdf", "second.pdf", "later.pdf"])
            db.expire_all()

            async def move(name: str, status: ApplicationStatus) -> None:
                application = await db.get(Application, {**ids, **theirs}[name])
                assert application is not None
                application.status = status
                await db.commit()

            for name in ("first.pdf", "second.pdf", "theirs.pdf"):
                await move(name, ApplicationStatus.SHORTLISTED)

            done = await client.post("/applications/attention/SHORTLISTED/done")
            assert done.status_code == HTTPStatus.NO_CONTENT, done.text
            response = await client.get("/applications/attention")
            assert response.json()["shortlisted"] == 0
            # The candidates are not moved, only left out of the card.
            assert len(await _files(client, "?status=SHORTLISTED")) == 2

            # Someone shortlisted since is new to the HR.
            await move("later.pdf", ApplicationStatus.SHORTLISTED)
            response = await client.get("/applications/attention")
            assert response.json()["shortlisted"] == 1
            assert await _files(client, "?status=SHORTLISTED&active=true&undone=SHORTLISTED") == [
                "later.pdf"
            ]

            # Done in one pile is not done in the next one they land in.
            await move("first.pdf", ApplicationStatus.FAILED)
            assert (await client.get("/applications/attention")).json()["unreadable"] == 1

            # Another HR's pile is theirs to mark.
            await client.post("/auth/logout")
            await client.post("/auth/login", json={"email": OTHER_EMAIL, "password": PHRASE})
            assert (await client.get("/applications/attention")).json()["shortlisted"] == 1

            unknown = await client.post("/applications/attention/EVERYONE/done")
            assert unknown.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())
