"""`GET /jobs/{job_id}/applications`, the CVs sent to one opening.

Three things are worth a test here and the rest is bookkeeping. The list is
scoped to the caller, so another HR's opening is a 404 and never an empty page.
It is keyset-paginated, so a CV uploaded while somebody is paging cannot make
them see a row twice or miss one, which matters because this is the endpoint
T14.4 **polls**. And the decision it reports is the *latest* screening, because
`cv_screenings` is append-only and a re-run leaves the old row in place.

Nothing writes a screening until T17, so the rows this module needs are
inserted directly through the model, which is also the only way to prove the
latest-wins rule before there is a worker that produces two.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.resource import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.hr_users.model import HrUser
from tests.database import PHRASE, committing_api, post_open_job, prepare_test_database, register_hr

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


def pdf(content: str) -> bytes:
    return f"%PDF-1.7\n{content}\n%%EOF".encode()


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


async def _a_job(client: AsyncClient) -> str:
    created = await post_open_job(client, A_JOB)
    assert created.status_code == HTTPStatus.CREATED
    job_id: str = created.json()["id"]
    return job_id


async def _upload(client: AsyncClient, job_id: str, names: list[str]) -> list[dict[str, Any]]:
    response = await client.post(
        f"/jobs/{job_id}/applications",
        files=[("files", (name, pdf(name), PDF_TYPE)) for name in names],
    )
    assert response.status_code == HTTPStatus.ACCEPTED
    accepted: list[dict[str, Any]] = response.json()["accepted"]
    assert len(accepted) == len(names)
    return accepted


async def _list(client: AsyncClient, job_id: str, query: str = "") -> Response:
    return await client.get(f"/jobs/{job_id}/applications{query}")


async def _screen(
    db: AsyncSession,
    hr_user_id: UUID,
    application_id: str,
    decision: ScreeningDecision,
    *,
    at: datetime,
    match_percent: int | None = None,
) -> None:
    """A screening row, written by hand because nothing produces one until T17.

    `created_at` is set explicitly rather than left to the column's default:
    `now()` is the *transaction's* start time, so two rows written together
    would share a value and could not be ordered by it, which the model says
    in as many words.
    """
    db.add(
        CvScreening(
            hr_user_id=hr_user_id,
            application_id=UUID(application_id),
            decision=decision,
            reason=f"decided {decision}",
            match_percent=match_percent,
            created_at=at,
        )
    )
    await db.commit()


def test_the_opening_lists_the_cvs_sent_to_it_newest_first() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _upload(client, job_id, ["priya.pdf", "rahul.pdf", "meera.pdf"])

            body = (await _list(client, job_id)).json()

            assert [item["cvFileName"] for item in body["items"]] == [
                "meera.pdf",
                "rahul.pdf",
                "priya.pdf",
            ]
            assert {item["status"] for item in body["items"]} == {ApplicationStatus.UPLOADED}
            assert body["nextCursor"] is None

    asyncio.run(check())


def test_an_opening_with_no_cvs_is_an_empty_page_not_an_error() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _list(client, job_id)

            assert response.status_code == HTTPStatus.OK
            assert response.json() == {"items": [], "nextCursor": None}

    asyncio.run(check())


def test_only_this_openings_cvs_are_listed() -> None:
    """Both openings are the caller's, so the scope alone would return both,
    the `job_id` filter is what keeps one opening's candidates out of the
    other's list."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            first = await _a_job(client)
            second = (await post_open_job(client, {**A_JOB, "title": "Staff Engineer"})).json()[
                "id"
            ]
            await _upload(client, first, ["priya.pdf"])
            await _upload(client, second, ["rahul.pdf"])

            body = (await _list(client, first)).json()

            assert [item["cvFileName"] for item in body["items"]] == ["priya.pdf"]

    asyncio.run(check())


def test_another_hrs_opening_is_not_found_rather_than_empty() -> None:
    """404, exactly as uploading to it gives. An empty page would be a
    different and misleading thing to say, and a 403 would confirm the id is
    real."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            theirs = await _a_job(client)
            await _upload(client, theirs, ["priya.pdf"])
            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)

            response = await _list(client, theirs)

            assert response.status_code == HTTPStatus.NOT_FOUND

    asyncio.run(check())


def test_an_opening_that_never_existed_is_not_found() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            assert (await _list(client, str(uuid4()))).status_code == HTTPStatus.NOT_FOUND

    asyncio.run(check())


def test_the_page_stops_at_the_limit_and_the_cursor_reaches_the_rest() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _upload(client, job_id, [f"cv-{index}.pdf" for index in range(5)])

            first = (await _list(client, job_id, "?limit=2")).json()
            assert [item["cvFileName"] for item in first["items"]] == ["cv-4.pdf", "cv-3.pdf"]
            assert first["nextCursor"] == first["items"][-1]["id"]

            second = (await _list(client, job_id, f"?limit=2&cursor={first['nextCursor']}")).json()
            assert [item["cvFileName"] for item in second["items"]] == ["cv-2.pdf", "cv-1.pdf"]

            last = (await _list(client, job_id, f"?limit=2&cursor={second['nextCursor']}")).json()
            assert [item["cvFileName"] for item in last["items"]] == ["cv-0.pdf"]
            # No cursor on the last page, which is the only thing a client
            # needs to know to stop.
            assert last["nextCursor"] is None

    asyncio.run(check())


def test_a_cv_uploaded_mid_page_does_not_shunt_the_next_one() -> None:
    """The reason paging is keyset rather than offset. This is the endpoint a
    screen polls while a batch is still arriving, so rows appear *above* the
    page somebody is reading, with an offset, page two would repeat a row that
    page one already showed."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _upload(client, job_id, [f"cv-{index}.pdf" for index in range(4)])

            first = (await _list(client, job_id, "?limit=2")).json()
            await _upload(client, job_id, ["late-arrival.pdf"])
            second = (await _list(client, job_id, f"?limit=2&cursor={first['nextCursor']}")).json()

            seen = [item["cvFileName"] for item in first["items"] + second["items"]]
            assert seen == ["cv-3.pdf", "cv-2.pdf", "cv-1.pdf", "cv-0.pdf"]
            assert len(set(seen)) == len(seen)

    asyncio.run(check())


def test_an_unscreened_cv_reports_no_decision() -> None:
    """Which is every row on `main` today: T14.1 queues `screen_application`
    and T17 is what registers it."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _upload(client, job_id, ["priya.pdf"])

            item = (await _list(client, job_id)).json()["items"][0]

            assert item["decision"] is None
            assert item["reason"] is None
            assert item["matchPercent"] is None
            assert item["failureReason"] is None
            assert item["candidateName"] is None

    asyncio.run(check())


def test_the_latest_screening_is_the_decision_that_stands() -> None:
    """`cv_screenings` is append-only, so a re-run leaves the previous row
    where it is. A list that reported the first one would show a verdict that
    was already superseded."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            (application,) = await _upload(client, job_id, ["priya.pdf"])
            earlier = datetime.now(UTC) - timedelta(minutes=5)
            await _screen(
                db,
                hr_user_id,
                application["applicationId"],
                ScreeningDecision.REJECT,
                at=earlier,
                match_percent=40,
            )
            await _screen(
                db,
                hr_user_id,
                application["applicationId"],
                ScreeningDecision.PASS,
                at=datetime.now(UTC),
                match_percent=90,
            )

            item = (await _list(client, job_id)).json()["items"][0]

            assert item["decision"] == ScreeningDecision.PASS
            # With the reason for the verdict it shows, from the screening that
            # stands, against the opening's bar (D23).
            assert item["reason"] == "90% match, at or above your 60% bar."
            # The % travels with the decision it belongs to (T39.1).
            assert item["matchPercent"] == 90

    asyncio.run(check())


def test_each_cv_reports_its_own_decision() -> None:
    """One query answers the whole page, so the risk worth a test is that it
    answers it with the wrong row, every application getting the newest
    screening of *any* of them."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            first, second, third = await _upload(
                client, job_id, ["priya.pdf", "rahul.pdf", "meera.pdf"]
            )
            await _screen(
                db,
                hr_user_id,
                first["applicationId"],
                ScreeningDecision.PASS,
                at=datetime.now(UTC) - timedelta(minutes=2),
            )
            await _screen(
                db,
                hr_user_id,
                second["applicationId"],
                ScreeningDecision.REVIEW,
                at=datetime.now(UTC),
            )

            items = {
                item["cvFileName"]: item["decision"]
                for item in (await _list(client, job_id)).json()["items"]
            }

            assert items == {"priya.pdf": "PASS", "rahul.pdf": "REVIEW", "meera.pdf": None}
            assert third["fileName"] == "meera.pdf"

    asyncio.run(check())


def test_a_failed_cv_carries_the_reason_the_hr_is_meant_to_read() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            (application,) = await _upload(client, job_id, ["priya.pdf"])

            row = await db.get(Application, UUID(application["applicationId"]))
            assert row is not None
            row.status = ApplicationStatus.FAILED
            row.failure_reason = "We could not read this CV."
            await db.commit()

            item = (await _list(client, job_id)).json()["items"][0]

            assert item["status"] == ApplicationStatus.FAILED
            assert item["failureReason"] == "We could not read this CV."

    asyncio.run(check())


def test_the_cv_text_and_the_object_name_are_never_published() -> None:
    """The endpoint a screen polls must not send a hundred CVs' worth of text
    on every poll, and the bucket's layout is ours."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _upload(client, job_id, ["priya.pdf"])

            item = (await _list(client, job_id)).json()["items"][0]

            assert not [
                key
                for key in item
                if "storage" in key.lower() or "uri" in key.lower() or "parsed" in key.lower()
            ]

    asyncio.run(check())


def test_a_page_size_outside_the_range_is_refused() -> None:
    """An unbounded list is a page that grows until it times out."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            too_many = await _list(client, job_id, f"?limit={MAX_PAGE_SIZE + 1}")
            none_at_all = await _list(client, job_id, "?limit=0")

            assert too_many.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert none_at_all.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert DEFAULT_PAGE_SIZE <= MAX_PAGE_SIZE

    asyncio.run(check())


def test_a_signed_out_caller_gets_nowhere() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await client.post("/auth/logout")

            assert (await _list(client, job_id)).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())
