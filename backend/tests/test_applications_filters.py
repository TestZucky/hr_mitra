"""Narrowing a candidate list, and the counts above it (T20.1).

With hundreds of CVs on an opening, the list is only useful if it can be cut
down — and every cut has to happen **in the database**, because a filter
applied to the page the browser already has is a filter that lies about
everything past the first page.

Three rules carry the weight here. The decision a row is filtered by is its
**latest** screening, because `cv_screenings` is append-only and a re-run
leaves the old row in place. **Pending is the absence of a screening**, not a
status — a CV waiting, being read, or unreadable are all things nobody has an
answer for. And a search term is **matched literally**: a box somebody types
into is where `%` and `_` arrive as characters, not as wildcards.

Nothing writes a screening until T17 and nothing parses skills until T16, so
those rows are written by hand — which is also the only way to prove the
latest-wins rule before there is a worker that produces two.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.features.applications.model import Application, ApplicationStatus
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
    "salaryMinLpa": "18.00",
    "salaryMaxLpa": "24.00",
}

NOW = datetime(2026, 9, 22, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def pdf(content: str) -> bytes:
    return f"%PDF-1.7\n{content}\n%%EOF".encode()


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


async def _upload(client: AsyncClient, job_id: str, names: list[str]) -> dict[str, str]:
    """The uploaded CVs, by file name — which is how every test below names one."""
    response = await client.post(
        f"/jobs/{job_id}/applications",
        files=[("files", (name, pdf(name), PDF_TYPE)) for name in names],
    )
    assert response.status_code == HTTPStatus.ACCEPTED
    accepted: list[dict[str, Any]] = response.json()["accepted"]
    return {item["fileName"]: item["applicationId"] for item in accepted}


async def _list(client: AsyncClient, job_id: str, query: str = "") -> Response:
    return await client.get(f"/jobs/{job_id}/applications{query}")


async def _names(client: AsyncClient, job_id: str, query: str = "") -> list[str]:
    response = await _list(client, job_id, query)
    assert response.status_code == HTTPStatus.OK, response.text
    return [item["cvFileName"] for item in response.json()["items"]]


async def _screen(
    db: AsyncSession,
    hr_user_id: UUID,
    application_id: str,
    decision: ScreeningDecision,
    *,
    at: datetime = NOW,
    match_percent: int | None = None,
) -> None:
    """A screening row, written by hand because nothing produces one until T17.

    `created_at` is set explicitly: `now()` is the *transaction's* start time,
    so two rows written together would share a value and could not be ordered
    by it.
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


async def _parsed(
    db: AsyncSession,
    application_id: str,
    *,
    name: str | None = None,
    skills: list[str] | None = None,
    status: ApplicationStatus | None = None,
) -> None:
    """What T16 would have written, and what T19.2 would have set."""
    application = await db.get(Application, UUID(application_id))
    assert application is not None
    if name is not None:
        application.candidate_name = name
    if skills is not None:
        application.cv_parsed_data = {
            "skills": [{"value": skill, "evidence": f"…{skill}…"} for skill in skills]
        }
    if status is not None:
        application.status = status
    await db.commit()


def test_a_decision_filter_returns_only_that_verdict() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf", "rahul.pdf", "meera.pdf"])
            await _screen(db, hr_user_id, uploaded["priya.pdf"], ScreeningDecision.PASS)
            await _screen(db, hr_user_id, uploaded["rahul.pdf"], ScreeningDecision.REJECT)

            assert await _names(client, job_id, "?decision=PASS") == ["priya.pdf"]
            assert await _names(client, job_id, "?decision=REJECT") == ["rahul.pdf"]
            # Never screened, so it is in neither — and in `PENDING` below.
            assert "meera.pdf" not in await _names(client, job_id, "?decision=REVIEW")

    asyncio.run(check())


def test_the_filter_follows_the_latest_screening_not_an_earlier_one() -> None:
    """The rule the whole table's shape forces. A candidate re-screened after
    the requirements were corrected must be filtered by the verdict that
    stands, or the list contradicts the candidate page."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf"])

            await _screen(db, hr_user_id, uploaded["priya.pdf"], ScreeningDecision.REJECT, at=NOW)
            await _screen(
                db,
                hr_user_id,
                uploaded["priya.pdf"],
                ScreeningDecision.PASS,
                at=NOW + timedelta(minutes=5),
            )

            assert await _names(client, job_id, "?decision=PASS") == ["priya.pdf"]
            assert await _names(client, job_id, "?decision=REJECT") == []

    asyncio.run(check())


def test_pending_is_every_cv_nothing_has_decided_about() -> None:
    """Waiting, being read, and unreadable are one pile: the question it
    answers is "what do I still have no answer for"."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf", "rahul.pdf", "meera.pdf"])
            await _screen(db, hr_user_id, uploaded["priya.pdf"], ScreeningDecision.PASS)
            await _parsed(db, uploaded["meera.pdf"], status=ApplicationStatus.FAILED)

            # The unreadable one is pending too: nobody has decided anything
            # about it, and it is exactly the row an HR needs to find.
            assert sorted(await _names(client, job_id, "?decision=PENDING")) == [
                "meera.pdf",
                "rahul.pdf",
            ]

    asyncio.run(check())


def test_status_and_decision_are_different_questions() -> None:
    """A shortlisted candidate still has the engine's verdict on them, and an
    HR filtering for one is not asking the other (T10.1)."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf", "rahul.pdf"])
            for name in uploaded:
                await _screen(db, hr_user_id, uploaded[name], ScreeningDecision.PASS)
            await _parsed(db, uploaded["priya.pdf"], status=ApplicationStatus.SHORTLISTED)

            assert await _names(client, job_id, "?status=SHORTLISTED") == ["priya.pdf"]
            # Both still pass; one of them has also been moved on.
            assert sorted(await _names(client, job_id, "?decision=PASS")) == [
                "priya.pdf",
                "rahul.pdf",
            ]
            # And the two combine with AND, which is what ticking both means.
            assert await _names(client, job_id, "?decision=PASS&status=SHORTLISTED") == [
                "priya.pdf"
            ]

    asyncio.run(check())


def test_search_finds_a_candidate_a_file_and_a_skill() -> None:
    """Three fields behind one box, because an HR looking for "Priya" and one
    looking for "Kubernetes" do not think of themselves as doing different
    things — and an unparsed CV is only findable by its file name."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["a.pdf", "b.pdf", "kubernetes-notes.pdf"])
            await _parsed(db, uploaded["a.pdf"], name="Priya Sharma", skills=["Python", "AWS"])
            await _parsed(db, uploaded["b.pdf"], name="Rahul Verma", skills=["Kubernetes"])

            assert await _names(client, job_id, "?search=priya") == ["a.pdf"]
            # By skill, case-insensitively.
            assert await _names(client, job_id, "?search=KUBERNETES") == [
                "kubernetes-notes.pdf",
                "b.pdf",
            ]
            # And a CV nobody has parsed is still findable, by its file.
            assert await _names(client, job_id, "?search=notes") == ["kubernetes-notes.pdf"]

    asyncio.run(check())


def test_a_wildcard_typed_into_the_search_box_is_a_character() -> None:
    """`_` matches any character to `ILIKE`. Left unescaped, a search for
    `priya_cv` quietly matches `priya-cv` as well — a list that answers with
    more than it was asked for."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _upload(client, job_id, ["priya_cv.pdf", "priya-cv.pdf"])

            assert await _names(client, job_id, "?search=priya_cv") == ["priya_cv.pdf"]
            # And `%` is not "everything".
            assert await _names(client, job_id, "?search=%25") == []

    asyncio.run(check())


def test_another_hr_screenings_cannot_reach_into_this_one_s_filter() -> None:
    """The decision filter is a subquery over `cv_screenings`, which is the one
    statement in this path built outside `Scope`. It is nested inside a scoped
    one, so it can only narrow — this is the test that says so."""

    async def check() -> None:
        async with committing_api() as (client, db):
            mine = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf"])
            await _screen(db, mine, uploaded["priya.pdf"], ScreeningDecision.PASS)

            # A second HR, screening their own CV as a REJECT at the same
            # moment. Nothing of theirs may appear in, or change, my list.
            other = await register_hr(db, OTHER_EMAIL, PHRASE)
            await db.commit()
            db.add(
                CvScreening(
                    hr_user_id=other,
                    application_id=UUID(uploaded["priya.pdf"]),
                    decision=ScreeningDecision.REJECT,
                    reason="not theirs to decide",
                    created_at=NOW + timedelta(hours=1),
                )
            )
            await db.commit()

            # Later, and a REJECT — and it changes nothing, because the
            # subquery only ever sees the caller's own rows.
            assert await _names(client, job_id, "?decision=PASS") == ["priya.pdf"]
            assert await _names(client, job_id, "?decision=REJECT") == []

    asyncio.run(check())


def test_a_filtered_list_still_pages_one_row_at_a_time() -> None:
    """Narrowing and paging have to work together: a cursor is a position in
    *this* query, so the filter has to travel with it."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["one.pdf", "two.pdf", "three.pdf"])
            for name in ("one.pdf", "three.pdf"):
                await _screen(db, hr_user_id, uploaded[name], ScreeningDecision.PASS)
            await _screen(db, hr_user_id, uploaded["two.pdf"], ScreeningDecision.REJECT)

            first = (await _list(client, job_id, "?decision=PASS&limit=1")).json()
            assert [item["cvFileName"] for item in first["items"]] == ["three.pdf"]
            assert first["nextCursor"] is not None

            second = (
                await _list(client, job_id, f"?decision=PASS&limit=1&cursor={first['nextCursor']}")
            ).json()
            assert [item["cvFileName"] for item in second["items"]] == ["one.pdf"]
            # The REJECT was never in this sequence, so there is nothing after.
            assert second["nextCursor"] is None

    asyncio.run(check())


def test_the_list_can_be_read_from_the_other_end() -> None:
    """Oldest first, paging on the same column in the other direction — which
    is what keeps a cursor meaning the same thing."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _upload(client, job_id, ["one.pdf", "two.pdf", "three.pdf"])

            assert await _names(client, job_id, "?sort=oldest") == [
                "one.pdf",
                "two.pdf",
                "three.pdf",
            ]

            first = (await _list(client, job_id, "?sort=oldest&limit=1")).json()
            after = first["nextCursor"]
            second = (await _list(client, job_id, f"?sort=oldest&limit=1&cursor={after}")).json()
            assert [item["cvFileName"] for item in second["items"]] == ["two.pdf"]

    asyncio.run(check())


def test_an_unknown_filter_value_is_refused_rather_than_ignored() -> None:
    """A filter that is silently dropped is a list that quietly answers a
    different question from the one the screen asked."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            for query in ("?decision=MAYBE", "?status=INTERVIEWED", "?sort=name"):
                response = await _list(client, job_id, query)
                assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, query

            # And a term nobody could mean: long enough to be a payload rather
            # than a search.
            too_long = await _list(client, job_id, f"?search={'a' * 200}")
            assert too_long.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_the_stats_count_the_opening_not_the_page() -> None:
    """The number this story exists for. They were counted in the browser from
    one page (T14.4), which held only while the free allowance was smaller than
    a page."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["a.pdf", "b.pdf", "c.pdf", "d.pdf"])
            await _screen(
                db, hr_user_id, uploaded["a.pdf"], ScreeningDecision.PASS, match_percent=80
            )
            await _screen(
                db, hr_user_id, uploaded["b.pdf"], ScreeningDecision.PASS, match_percent=50
            )
            await _screen(
                db, hr_user_id, uploaded["c.pdf"], ScreeningDecision.REVIEW, match_percent=90
            )

            response = await client.get(f"/jobs/{job_id}/applications/stats")

            assert response.status_code == HTTPStatus.OK
            assert response.json() == {
                "total": 4,
                "passed": 2,
                "review": 1,
                "rejected": 0,
                "pending": 1,
                # a (80) and c (90) against the default bar of 60 (T39.2).
                "meetsBar": 2,
            }

    asyncio.run(check())


def test_meeting_the_bar_is_at_or_above_it_and_never_a_rejection() -> None:
    """T39.2, D17. The bar is a filter over the %, with one exception the
    filter cannot argue with: a REJECT stands whatever its %."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            assert (
                await client.patch(f"/jobs/{job_id}", json={"minMatchPercent": 70})
            ).status_code == HTTPStatus.OK
            uploaded = await _upload(
                client,
                job_id,
                [
                    "exactly.pdf",
                    "above.pdf",
                    "below.pdf",
                    "rejected.pdf",
                    "no-percent.pdf",
                ],
            )
            for name, decision, percent in [
                ("exactly.pdf", ScreeningDecision.PASS, 70),
                ("above.pdf", ScreeningDecision.REVIEW, 90),
                ("below.pdf", ScreeningDecision.PASS, 69),
                ("rejected.pdf", ScreeningDecision.REJECT, 95),
                # Screened before T39: no %, so nothing to compare.
                ("no-percent.pdf", ScreeningDecision.PASS, None),
            ]:
                await _screen(db, hr_user_id, uploaded[name], decision, match_percent=percent)

            assert sorted(await _names(client, job_id, "?meetsBar=true")) == [
                "above.pdf",
                "exactly.pdf",
            ]

    asyncio.run(check())


def test_changing_the_bar_changes_the_list_and_nothing_else() -> None:
    """ "Updating the % will just be a filter change": no screening is written
    or rewritten, and the same CV moves in and out of the list."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf"])
            await _screen(
                db, hr_user_id, uploaded["priya.pdf"], ScreeningDecision.PASS, match_percent=65
            )

            assert await _names(client, job_id, "?meetsBar=true") == ["priya.pdf"]

            await client.patch(f"/jobs/{job_id}", json={"minMatchPercent": 80})

            assert await _names(client, job_id, "?meetsBar=true") == []
            assert await db.scalar(select(func.count()).select_from(CvScreening)) == 1

    asyncio.run(check())


def test_every_cv_is_held_to_its_own_opening_s_bar() -> None:
    """Across openings (T37), each row meets or misses its own opening's bar —
    never another's. The same 60% clears a lenient opening and not a strict
    one."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            lenient = await _a_job(client)
            strict = (
                await post_open_job(
                    client, {**A_JOB, "title": "Staff Engineer", "minMatchPercent": 90}
                )
            ).json()["id"]
            await client.patch(f"/jobs/{lenient}", json={"minMatchPercent": 50})
            easy = await _upload(client, lenient, ["lenient.pdf"])
            hard = await _upload(client, strict, ["strict.pdf"])
            for uploaded, name in [(easy, "lenient.pdf"), (hard, "strict.pdf")]:
                await _screen(
                    db, hr_user_id, uploaded[name], ScreeningDecision.PASS, match_percent=60
                )

            response = await client.get("/applications?meetsBar=true")

            assert [item["cvFileName"] for item in response.json()["items"]] == ["lenient.pdf"]

    asyncio.run(check())


def test_another_hr_s_screening_cannot_lift_a_cv_over_the_bar() -> None:
    """The % half of the filter is a subquery built outside `Scope`, like the
    decision one — so, like that one, it must only ever see the caller's rows."""

    async def check() -> None:
        async with committing_api() as (client, db):
            mine = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf"])
            await _screen(db, mine, uploaded["priya.pdf"], ScreeningDecision.PASS, match_percent=10)

            other = await register_hr(db, OTHER_EMAIL, PHRASE)
            await db.commit()
            db.add(
                CvScreening(
                    hr_user_id=other,
                    application_id=UUID(uploaded["priya.pdf"]),
                    decision=ScreeningDecision.PASS,
                    reason="not theirs to decide",
                    match_percent=100,
                    created_at=NOW + timedelta(hours=1),
                )
            )
            await db.commit()

            assert await _names(client, job_id, "?meetsBar=true") == []

    asyncio.run(check())


def test_the_stats_are_of_the_whole_opening_however_the_list_is_filtered() -> None:
    """They are what the filters are *chosen* from. A count that shrank as you
    narrowed would be the size of the page already on screen."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["a.pdf", "b.pdf"])
            await _screen(db, hr_user_id, uploaded["a.pdf"], ScreeningDecision.PASS)

            assert await _names(client, job_id, "?decision=PASS") == ["a.pdf"]

            assert (await client.get(f"/jobs/{job_id}/applications/stats")).json()["total"] == 2

    asyncio.run(check())


def test_another_hr_s_opening_has_no_stats_to_report() -> None:
    """404, exactly as the list gives: a 403 would confirm the id is real."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            await client.post("/auth/logout")
            await _sign_in(client, db, email=OTHER_EMAIL)

            response = await client.get(f"/jobs/{job_id}/applications/stats")

            assert response.status_code == HTTPStatus.NOT_FOUND

    asyncio.run(check())


def test_the_backlog_reports_what_the_pipeline_has_not_finished_with() -> None:
    """The measurement an alert about a dead worker is written against (T28.3).

    Unscoped on purpose — it is a number about the service, not about anybody's
    data — which is why it returns counts and ages and no rows at all.
    """

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["a.pdf", "b.pdf", "c.pdf"])
            await _parsed(db, uploaded["a.pdf"], status=ApplicationStatus.PROCESSING)
            await _parsed(db, uploaded["b.pdf"], status=ApplicationStatus.SCREENED)

            from app.features.applications import repository

            db.expire_all()
            backlog = {stuck.state: stuck for stuck in await repository.backlog(db)}

            # One waiting, one being worked on, and the screened one is not the
            # pipeline's problem any more.
            assert backlog[ApplicationStatus.UPLOADED].waiting == 1
            assert backlog[ApplicationStatus.PROCESSING].waiting == 1
            assert ApplicationStatus.SCREENED not in backlog
            # And an age for each, from the database's clock rather than the
            # app's — three containers with three wrong clocks would otherwise
            # report three different backlogs for the same row.
            assert backlog[ApplicationStatus.UPLOADED].oldest_seconds >= 0

    asyncio.run(check())


def test_an_empty_backlog_is_reported_as_zero_rather_than_left_out() -> None:
    """A state with nothing in it still has to be published: a gauge that stops
    being reported keeps its last value, which is how a cleared backlog goes on
    paging somebody."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            from app.features.applications import repository

            states = {stuck.state: stuck.waiting for stuck in await repository.backlog(db)}

            assert states == {ApplicationStatus.UPLOADED: 0, ApplicationStatus.PROCESSING: 0}

    asyncio.run(check())
