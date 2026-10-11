"""`PATCH /jobs/{job_id}`, editing an opening and moving it through its life.

The part worth protecting is the lifecycle. A job that can go backwards is a
job whose applications belong to no particular round.
"""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.audit_logs.model import AuditLog
from app.features.hr_users.model import HrUser
from app.features.jobs.model import Job, JobStatus
from app.features.jobs.service import JOB_CLOSED, JOB_PUBLISHED, JOB_UPDATED
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"

A_JOB: dict[str, Any] = {
    "title": "Senior Backend Engineer",
    "description": "Python and PostgreSQL.",
    "department": "Engineering",
    "location": "Pune",
    "workMode": "HYBRID",
    "salaryPeriod": "YEAR",
    "salaryMin": 1800000,
    "salaryMax": 2400000,
    "experience": "5 to 8 years",
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in(client: AsyncClient, db: AsyncSession, email: str = EMAIL) -> None:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


async def _a_job(client: AsyncClient) -> str:
    created = await client.post("/jobs", json=A_JOB)
    assert created.status_code == HTTPStatus.CREATED
    job_id: str = created.json()["id"]
    return job_id


async def _patch(client: AsyncClient, job_id: str, **changes: Any) -> Response:
    return await client.patch(f"/jobs/{job_id}", json=changes)


async def _actions(db: AsyncSession) -> list[str]:
    db.expire_all()
    return [
        entry.action for entry in (await db.scalars(select(AuditLog).order_by(AuditLog.id))).all()
    ]


def test_a_draft_can_be_published() -> None:
    """The whole reason this endpoint exists: until now a job could be entered
    and never got live."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _patch(client, job_id, status=JobStatus.OPEN)

            assert response.status_code == HTTPStatus.OK
            assert response.json()["status"] == JobStatus.OPEN
            assert (await client.get(f"/jobs/{job_id}")).json()["status"] == JobStatus.OPEN

    asyncio.run(check())


def test_publishing_is_its_own_event_in_the_trail() -> None:
    """`job.updated` would not tell anybody a role went live."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            await _patch(client, job_id, status=JobStatus.OPEN)
            await _patch(client, job_id, status=JobStatus.CLOSED)

            assert await _actions(db) == [
                "auth.signed_in",
                "job.created",
                JOB_PUBLISHED,
                JOB_CLOSED,
            ]

    asyncio.run(check())


def test_a_paused_opening_can_be_resumed_or_closed() -> None:
    """Pausing is not closing (T36): a paused round is the same round, so it
    goes back and forth with OPEN, and can still be ended."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            for status in (JobStatus.OPEN, JobStatus.HOLD, JobStatus.OPEN, JobStatus.HOLD):
                response = await _patch(client, job_id, status=status)
                assert response.status_code == HTTPStatus.OK
                assert response.json()["status"] == status
            assert (await _patch(client, job_id, status=JobStatus.CLOSED)).status_code == (
                HTTPStatus.OK
            )

    asyncio.run(check())


def test_a_draft_cannot_be_paused() -> None:
    """Paused is a state of recruiting, and a draft has not started."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _patch(client, job_id, status=JobStatus.HOLD)

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "INVALID_STATUS_CHANGE"

    asyncio.run(check())


@pytest.mark.parametrize(
    ("first", "then"),
    [
        (JobStatus.OPEN, JobStatus.DRAFT),
        (JobStatus.CLOSED, JobStatus.OPEN),
        (JobStatus.CLOSED, JobStatus.DRAFT),
        (JobStatus.CLOSED, JobStatus.HOLD),
    ],
    ids=["unpublish", "reopen", "back to draft", "pause a closed one"],
)
def test_a_job_cannot_go_backwards(first: str, then: str) -> None:
    """Applications accumulate against an opening. A job that can be reopened
    is one whose candidates belong to no particular round."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _patch(client, job_id, status=first)

            response = await _patch(client, job_id, status=then)

            assert response.status_code == HTTPStatus.CONFLICT
            assert (await client.get(f"/jobs/{job_id}")).json()["status"] == first

    asyncio.run(check())


def test_an_unknown_status_is_a_typo_not_a_conflict() -> None:
    """422 and 409 answer different questions: one is "no such thing", the
    other "not from here"."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _patch(client, job_id, status="PAUSED")

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert [error["field"] for error in response.json()["errors"]] == ["status"]

    asyncio.run(check())


def test_a_closed_job_is_a_record_not_a_draft() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _patch(client, job_id, status=JobStatus.CLOSED)

            response = await _patch(client, job_id, title="Renamed after the fact")

            assert response.status_code == HTTPStatus.CONFLICT
            assert response.json()["code"] == "JOB_CLOSED"
            assert (await client.get(f"/jobs/{job_id}")).json()["title"] == A_JOB["title"]

    asyncio.run(check())


def test_only_what_was_sent_changes() -> None:
    """What separates PATCH from PUT: everything absent is left alone."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _patch(client, job_id, title="Staff Backend Engineer")

            body = response.json()
            assert body["title"] == "Staff Backend Engineer"
            assert body["department"] == A_JOB["department"]
            assert body["salaryMin"] == A_JOB["salaryMin"]
            # Recorded as an edit, distinct from going live.
            assert await _actions(db) == ["auth.signed_in", "job.created", JOB_UPDATED]

    asyncio.run(check())


def test_an_explicit_null_clears_an_optional_field() -> None:
    """Which is why `exclude_unset` matters: omitted and null mean different
    things, and a default cannot tell them apart."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            assert (await client.get(f"/jobs/{job_id}")).json()["experience"]

            response = await _patch(client, job_id, experience=None)

            assert response.json()["experience"] is None

    asyncio.run(check())


def test_lowering_only_the_maximum_cannot_invert_the_band() -> None:
    """The gap a partial update opens: each field is valid on its own, and the
    pair is not."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _patch(client, job_id, salaryMax=1_000_000)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert [error["field"] for error in response.json()["errors"]] == ["salaryMax"]
            assert (await client.get(f"/jobs/{job_id}")).json()["salaryMax"] == 2_400_000

    asyncio.run(check())


def test_a_band_moved_to_a_month_reads_back_and_keeps_the_old_columns_in_step() -> None:
    """2026-10-05: a cook's ₹25,000 to ₹32,000 a month. The legacy LPA pair
    follows it, so the previous release, rolled back to, reads 3 to 3.84."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _patch(
                client, job_id, salaryPeriod="MONTH", salaryMin=25_000, salaryMax=32_000
            )

            assert response.status_code == HTTPStatus.OK
            body = response.json()
            assert (body["salaryPeriod"], body["salaryMin"], body["salaryMax"]) == (
                "MONTH",
                25_000,
                32_000,
            )
            job = (await db.execute(select(Job).where(Job.id == UUID(job_id)))).scalar_one()
            assert (job.salary_min_lpa, job.salary_max_lpa) == (Decimal("3.00"), Decimal("3.84"))

    asyncio.run(check())


def test_a_period_cannot_be_taken_away_from_its_amounts() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _patch(client, job_id, salaryPeriod=None)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert [error["field"] for error in response.json()["errors"]] == ["salaryPeriod"]

    asyncio.run(check())


def test_the_strictness_bar_starts_at_sixty_and_can_be_set_and_changed() -> None:
    """T39.2. Asked for on the form, and 60 when it is not, then changed on
    the opening like any other detail."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            left_alone = await _a_job(client)
            chosen = await client.post("/jobs", json={**A_JOB, "minMatchPercent": 75})

            assert (await client.get(f"/jobs/{left_alone}")).json()["minMatchPercent"] == 60
            assert chosen.json()["minMatchPercent"] == 75

            changed = await _patch(client, left_alone, minMatchPercent=40)

            assert changed.status_code == HTTPStatus.OK
            assert changed.json()["minMatchPercent"] == 40

    asyncio.run(check())


def test_the_work_mode_can_be_changed_but_not_cleared() -> None:
    """What Maya tells a candidate who asks, so once said it stays said."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            changed = await _patch(client, job_id, workMode="REMOTE")
            cleared = await _patch(client, job_id, workMode=None)

            assert changed.json()["workMode"] == "REMOTE"
            assert cleared.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert "workMode" in cleared.text

    asyncio.run(check())


@pytest.mark.parametrize("bar", [None, -1, 101])
def test_a_bar_must_be_a_number_from_nought_to_a_hundred(bar: int | None) -> None:
    """Every opening has one, so null is a 422 naming the field, not the
    500 the NOT NULL behind it would otherwise produce."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _patch(client, job_id, minMatchPercent=bar)

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert "minMatchPercent" in response.text

    asyncio.run(check())


def test_another_hrs_job_cannot_be_edited() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db, "mine@northwind.test")
            job_id = await _a_job(client)
            await client.post("/auth/logout")
            await _sign_in(client, db, "theirs@bluepeak.test")

            response = await _patch(client, job_id, status=JobStatus.OPEN)

            assert response.status_code == HTTPStatus.NOT_FOUND

    asyncio.run(check())


def test_an_unknown_field_is_rejected() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await _patch(client, job_id, requirementsStatus="READY")

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_the_hike_cap_is_optional_bounded_and_can_be_turned_off() -> None:
    """What Maya offers over a candidate's current salary instead of the pay
    band. Left out, or cleared, she only notes the expectation."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            left_out = await _a_job(client)
            chosen = await client.post("/jobs", json={**A_JOB, "maxHikePercent": 30})
            absurd = await client.post("/jobs", json={**A_JOB, "maxHikePercent": 500})

            assert (await client.get(f"/jobs/{left_out}")).json()["maxHikePercent"] is None
            assert chosen.json()["maxHikePercent"] == 30
            assert absurd.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert "maxHikePercent" in absurd.text

            cleared = await _patch(client, chosen.json()["id"], maxHikePercent=None)

            assert cleared.status_code == HTTPStatus.OK
            assert cleared.json()["maxHikePercent"] is None

    asyncio.run(check())


def test_the_work_rights_boxes_are_off_unless_ticked_and_stay_editable() -> None:
    """Whether candidates must be allowed to work in the opening's country,
    and whether a visa is sponsored (2026-10-11). Off by default; null is a
    422, not a way to unset them."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            left_out = await _a_job(client)
            ticked = await client.post(
                "/jobs", json={**A_JOB, "needsWorkRights": True, "sponsorsVisa": True}
            )

            plain = (await client.get(f"/jobs/{left_out}")).json()
            assert (plain["needsWorkRights"], plain["sponsorsVisa"]) == (False, False)
            assert (ticked.json()["needsWorkRights"], ticked.json()["sponsorsVisa"]) == (True, True)

            changed = await _patch(client, left_out, needsWorkRights=True)
            nulled = await _patch(client, left_out, sponsorsVisa=None)

            assert changed.json()["needsWorkRights"] is True
            assert nulled.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_a_published_opening_keeps_what_its_candidates_are_judged_against() -> None:
    """Agreed 2026-10-02: an edit after CVs arrive would judge new candidates
    against a different role than the ones already screened. Fixed once
    published; the bar, pay and department stay editable."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            assert (await _patch(client, job_id, title="Backend Engineer")).status_code == 200
            await _patch(client, job_id, status=JobStatus.OPEN)

            for change in (
                {"title": "Staff Engineer"},
                {"description": "Go and Kafka."},
                {"location": "Mumbai"},
                {"experience": "1 to 2 years"},
            ):
                refused = await _patch(client, job_id, **change)
                assert refused.status_code == HTTPStatus.CONFLICT, change
                assert refused.json()["code"] == "JOB_PUBLISHED"
            requirements = await client.put(
                f"/jobs/{job_id}/requirements", json={"requirements": []}
            )
            assert requirements.status_code == HTTPStatus.CONFLICT

            allowed = await _patch(
                client, job_id, minMatchPercent=70, salaryMax=3_000_000, department="Platform"
            )
            assert allowed.status_code == HTTPStatus.OK
            # Sending a fixed field unchanged is not a change.
            same = await _patch(client, job_id, title="Backend Engineer")
            assert same.status_code == HTTPStatus.OK

    asyncio.run(check())
