"""Narrowing a candidate list, and the counts above it (T20.1).

With hundreds of CVs on an opening, the list is only useful if it can be cut
down, and every cut has to happen **in the database**, because a filter
applied to the page the browser already has is a filter that lies about
everything past the first page.

Three rules carry the weight here. The decision a row is filtered by is its
**latest** screening, because `cv_screenings` is append-only and a re-run
leaves the old row in place. **Pending is the absence of a screening**, not a
status, a CV waiting, being read, or unreadable are all things nobody has an
answer for. And a search term is **matched literally**: a box somebody types
into is where `%` and `_` arrive as characters, not as wildcards.

Nothing writes a screening until T17 and nothing parses skills until T16, so
those rows are written by hand, which is also the only way to prove the
latest-wins rule before there is a worker that produces two.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import Integer, String, column, func, select, values
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.features.applications.model import Application, ApplicationStatus
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.cv_screenings.policy import against_bar
from app.features.cv_screenings.repository import _standing
from app.features.hr_users.model import HrUser
from app.features.interviews.model import Interview, InterviewResult, InterviewStatus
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
    """The uploaded CVs, by file name, which is how every test below names one."""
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
            # Never screened, so it is in neither, and in `PENDING` below.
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


def test_a_file_that_was_not_a_cv_is_listed_and_counted_only_by_name() -> None:
    """A job description uploaded with the CVs (2026-10-05) is nobody's
    candidate: out of the list, the pending pile and the total, and still
    there for the note that names it."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf", "jd.pdf"])
            await _parsed(db, uploaded["jd.pdf"], status=ApplicationStatus.NOT_A_CV)

            assert await _names(client, job_id) == ["priya.pdf"]
            assert await _names(client, job_id, "?decision=PENDING") == ["priya.pdf"]
            assert await _names(client, job_id, "?status=NOT_A_CV") == ["jd.pdf"]
            stats = (await client.get(f"/jobs/{job_id}/applications/stats")).json()
            assert stats["total"] == 1
            assert stats["pending"] == 1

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
    things, and an unparsed CV is only findable by its file name."""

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
    `priya_cv` quietly matches `priya-cv` as well, a list that answers with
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
    one, so it can only narrow, this is the test that says so."""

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

            # Later, and a REJECT, and it changes nothing, because the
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
    """Oldest first, paging on the same column in the other direction, which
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
    a page. Counted as each CV stands against the bar (D23)."""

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
            # Against the default bar of 60: a (80) and c (90) pass, b (50) is
            # more than five points under it, d is not screened yet.
            assert response.json() == {
                "total": 4,
                "passed": 2,
                "review": 0,
                "rejected": 1,
                "pending": 1,
                "invited": 0,
                "attended": 0,
                "waiting": 0,
                "notAttended": 0,
                "callPassed": 0,
                "callUnsure": 0,
                "callFailed": 0,
                "shortlisted": 0,
                "aiCallsUsed": 0,
            }

    asyncio.run(check())


def test_the_stats_follow_a_candidate_through_the_telephonic_round() -> None:
    """Past the AI analysis: who was sent a link, who took the call, how it was
    scored, and who was shortlisted. A candidate called twice counts once, by
    their latest call."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(
                client,
                job_id,
                [
                    "shortlisted.pdf",
                    "called-twice.pdf",
                    "scoring.pdf",
                    "waiting.pdf",
                    "expired.pdf",
                ],
            )
            now = datetime.now(UTC)

            def call(name: str, **fields: Any) -> None:
                db.add(
                    Interview(
                        hr_user_id=hr_user_id,
                        application_id=UUID(uploaded[name]),
                        token_hash=f"{name}-{len(db.new)}",
                        questions=["What do you do?"],
                        **{"expires_at": now + timedelta(days=5), **fields},
                    )
                )

            def done(name: str, result: str | None, at: datetime) -> None:
                call(name, status=InterviewStatus.COMPLETED, completed_at=at, result=result)

            done("shortlisted.pdf", InterviewResult.PASS, now)
            done("called-twice.pdf", InterviewResult.UNSURE, now - timedelta(days=2))
            done("called-twice.pdf", InterviewResult.FAIL, now)
            done("scoring.pdf", None, now)
            call("waiting.pdf")
            call("expired.pdf", expires_at=now - timedelta(days=1))
            await db.commit()
            await _parsed(db, uploaded["shortlisted.pdf"], status=ApplicationStatus.SHORTLISTED)

            response = await client.get(f"/jobs/{job_id}/applications/stats")

            assert response.status_code == HTTPStatus.OK
            counts = response.json()
            assert {key: counts[key] for key in list(counts)[5:]} == {
                "invited": 5,
                "attended": 3,
                "waiting": 1,
                "notAttended": 1,
                "callPassed": 1,
                "callUnsure": 0,
                "callFailed": 1,
                "shortlisted": 1,
                # Six links, none given back: the one called twice used two.
                "aiCallsUsed": 6,
            }

    asyncio.run(check())


def test_the_bar_decides_the_verdict_except_for_a_failed_rule() -> None:
    """D23. At or above the bar is PASS, up to five points under it REVIEW,
    further under REJECT, and a REJECT from a failed hard rule stands at any
    %. (No % at all is `test_decision_policy`'s: five CVs is the free
    allowance a test HR has.)"""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            assert (
                await client.patch(f"/jobs/{job_id}", json={"minMatchPercent": 70})
            ).status_code == HTTPStatus.OK
            screened = [
                ("exactly.pdf", ScreeningDecision.PASS, 70),
                ("above.pdf", ScreeningDecision.REVIEW, 90),
                ("edge-of-grey.pdf", ScreeningDecision.PASS, 65),
                ("under-grey.pdf", ScreeningDecision.PASS, 64),
                ("failed-a-rule.pdf", ScreeningDecision.REJECT, 95),
            ]
            uploaded = await _upload(client, job_id, [name for name, _, _ in screened])
            for name, decision, percent in screened:
                await _screen(db, hr_user_id, uploaded[name], decision, match_percent=percent)

            assert sorted(await _names(client, job_id, "?decision=PASS")) == [
                "above.pdf",
                "exactly.pdf",
            ]
            assert sorted(await _names(client, job_id, "?decision=REVIEW")) == [
                "edge-of-grey.pdf",
            ]
            assert sorted(await _names(client, job_id, "?decision=REJECT")) == [
                "failed-a-rule.pdf",
                "under-grey.pdf",
            ]

    asyncio.run(check())


def test_moving_the_bar_re_labels_the_cv_and_writes_nothing() -> None:
    """The verdict is worked out as the list is read, so the same CV moves
    from PASS to REVIEW to REJECT as the bar rises, and no screening is
    written or rewritten on the way."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf"])
            await _screen(
                db, hr_user_id, uploaded["priya.pdf"], ScreeningDecision.PASS, match_percent=65
            )

            async def verdict() -> str:
                return str((await _list(client, job_id)).json()["items"][0]["decision"])

            assert await verdict() == ScreeningDecision.PASS
            await client.patch(f"/jobs/{job_id}", json={"minMatchPercent": 68})
            assert await verdict() == ScreeningDecision.REVIEW
            await client.patch(f"/jobs/{job_id}", json={"minMatchPercent": 80})
            assert await verdict() == ScreeningDecision.REJECT
            assert await db.scalar(select(func.count()).select_from(CvScreening)) == 1

    asyncio.run(check())


def test_lowering_the_bar_moves_whoever_passes_now_and_raising_it_moves_nobody_back() -> None:
    """A PASS goes on to the telephonic round (D23), whether it passed when it
    was screened or because the HR lowered the bar later. Raising the bar does
    not pull anybody out of a round they were put in."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf"])
            await _screen(
                db, hr_user_id, uploaded["priya.pdf"], ScreeningDecision.PASS, match_percent=57
            )
            await _parsed(db, uploaded["priya.pdf"], status=ApplicationStatus.SCREENED)

            async def status() -> str:
                return str((await _list(client, job_id)).json()["items"][0]["status"])

            assert await status() == ApplicationStatus.SCREENED  # 57 on a 60 bar: REVIEW
            await client.patch(f"/jobs/{job_id}", json={"minMatchPercent": 55})
            assert await status() == ApplicationStatus.TELEPHONIC_ROUND
            await client.patch(f"/jobs/{job_id}", json={"minMatchPercent": 90})
            assert await status() == ApplicationStatus.TELEPHONIC_ROUND

    asyncio.run(check())


def test_lowering_the_bar_brings_back_a_candidate_the_hr_rejected() -> None:
    """Decided 2026-09-27: a candidate the HR rejected on their CV, who passes
    at the lower bar, goes back to the telephonic round. One who was rejected
    after an AI interview stays rejected: the call, not the bar, was why."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["rejected.pdf", "after-a-call.pdf"])
            for name in uploaded:
                await _screen(
                    db, hr_user_id, uploaded[name], ScreeningDecision.PASS, match_percent=57
                )
                await _parsed(db, uploaded[name], status=ApplicationStatus.REJECTED)
            db.add(
                Interview(
                    hr_user_id=hr_user_id,
                    application_id=UUID(uploaded["after-a-call.pdf"]),
                    token_hash="a-completed-interview",  # noqa: S106 - a test row, not a credential
                    expires_at=NOW + timedelta(days=10),
                    questions=["What do you do?"],
                    status=InterviewStatus.COMPLETED,
                    completed_at=NOW,
                )
            )
            await db.commit()

            await client.patch(f"/jobs/{job_id}", json={"minMatchPercent": 55})

            statuses = {
                item["cvFileName"]: item["status"]
                for item in (await _list(client, job_id)).json()["items"]
            }
            assert statuses == {
                "rejected.pdf": ApplicationStatus.TELEPHONIC_ROUND,
                "after-a-call.pdf": ApplicationStatus.REJECTED,
            }

    asyncio.run(check())


def test_every_cv_is_held_to_its_own_opening_s_bar() -> None:
    """Across openings (T37), each row stands against its own opening's bar,
    never another's. The same 60% passes a lenient opening and not a strict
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

            response = await client.get("/applications?decision=PASS")

            assert [item["cvFileName"] for item in response.json()["items"]] == ["lenient.pdf"]

    asyncio.run(check())


def test_another_hr_s_screening_cannot_lift_a_cv_over_the_bar() -> None:
    """The verdict is a subquery built outside `Scope`, so it must only ever
    see the caller's rows, a newer screening under another HR's id, at 100%,
    decides nothing here."""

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

            assert await _names(client, job_id, "?decision=PASS") == []
            assert await _names(client, job_id, "?decision=REJECT") == ["priya.pdf"]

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

    Unscoped on purpose, it is a number about the service, not about anybody's
    data, which is why it returns counts and ages and no rows at all.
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
            # app's, three containers with three wrong clocks would otherwise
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


def test_the_lists_and_the_rows_apply_the_same_rule() -> None:
    """The tabs and counts filter by the verdict in SQL; each row is labelled
    by it in Python (`policy.against_bar`). Two copies of one rule, so every
    case, each side of each edge, a failed rule, no %, no bar, is run
    through both and compared."""
    cases = [
        (decision, percent, bar, must)
        for decision in ScreeningDecision
        for percent in (None, 0, 54, 55, 59, 60, 61, 100)
        for bar in (None, 0, 3, 60, 100)
        # The must-have gate (2026-10-02): none, each side of it.
        for must in (None, 59, 60)
    ]

    async def check() -> None:
        async with committing_api() as (_, db):
            rows = values(
                column("decision", String),
                column("match_percent", Integer),
                column("min_match_percent", Integer),
                column("must_have_percent", Integer),
                name="cases",
            ).data([(decision.value, percent, bar, must) for decision, percent, bar, must in cases])
            in_sql = (await db.execute(select(_standing(rows, rows.c.min_match_percent)))).scalars()

            assert list(in_sql) == [
                against_bar(decision, percent, bar, must).value
                for decision, percent, bar, must in cases
            ]

    asyncio.run(check())


def test_a_review_the_hr_moves_on_reads_as_a_pass() -> None:
    """Moving a grey-area candidate to the telephonic round is the HR passing
    them, so the row, the tabs and the counts all say PASS, and keep saying it
    whatever the bar does next."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = await _a_job(client)
            uploaded = await _upload(client, job_id, ["priya.pdf"])
            application_id = uploaded["priya.pdf"]
            await _screen(db, hr_user_id, application_id, ScreeningDecision.PASS, match_percent=57)
            await _parsed(db, application_id, status=ApplicationStatus.SCREENED)
            assert await _names(client, job_id, "?decision=REVIEW") == ["priya.pdf"]

            seen = (await client.get(f"/applications/{application_id}")).json()
            moved = await client.put(
                f"/applications/{application_id}/decision",
                json={"decision": "TELEPHONIC_ROUND", "expectedUpdatedAt": seen["updatedAt"]},
            )
            assert moved.status_code == HTTPStatus.OK
            assert moved.json()["screening"]["decision"] == ScreeningDecision.PASS

            item = (await _list(client, job_id)).json()["items"][0]
            assert item["decision"] == ScreeningDecision.PASS
            assert item["reason"].startswith("Moved on past the AI analysis")
            assert await _names(client, job_id, "?decision=PASS") == ["priya.pdf"]
            assert await _names(client, job_id, "?decision=REVIEW") == []
            stats = (await client.get(f"/jobs/{job_id}/applications/stats")).json()
            assert (stats["passed"], stats["review"]) == (1, 0)

            await client.patch(f"/jobs/{job_id}", json={"minMatchPercent": 95})
            assert await _names(client, job_id, "?decision=PASS") == ["priya.pdf"]
            assert await _names(client, job_id, "?decision=REJECT") == []

    asyncio.run(check())
