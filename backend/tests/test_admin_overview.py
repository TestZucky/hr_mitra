"""`GET /admin/overview` — the whole product in numbers (T41.2).

What is worth protecting is that the numbers are **right across HRs**: every
HR's rows are counted, the 7- and 30-day windows cut where they say, a CV
counts at its latest decision rather than at every screening it has had, and
a quiet day is a zero in the series rather than a gap. Who may ask is
`test_admin_access.py`'s business.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import Scope
from app.features.applications.model import Application, ApplicationStatus
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.hr_users.model import HrUser
from app.features.jobs.model import Job, JobStatus
from tests.database import PHRASE, api, prepare_test_database, register_hr

OWNER = "owner@hrmitra.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _hr(db: AsyncSession, email: str, *, verified: bool, joined: datetime) -> Scope:
    hr_user_id = await register_hr(db, email, PHRASE, verified=verified)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.created_at = joined
    await db.flush()
    return Scope(db, hr_user_id)


async def _opening(scope: Scope, status: JobStatus, *, archived: bool = False) -> UUID:
    job = await scope.insert(
        Job(
            title=f"{status} opening",
            description="Python.",
            status=status,
            archived_at=datetime.now(UTC) if archived else None,
        )
    )
    return job.id


async def _cv(
    scope: Scope,
    job_id: UUID,
    name: str,
    *,
    uploaded: datetime,
    status: ApplicationStatus = ApplicationStatus.SCREENED,
) -> UUID:
    application = await scope.insert(
        Application(
            job_id=job_id,
            cv_file_name=f"{name}.pdf",
            cv_content_hash=name,
            status=status,
            created_at=uploaded,
        )
    )
    return application.id


async def _screened(
    scope: Scope, application_id: UUID, decision: ScreeningDecision, *, at: datetime
) -> None:
    await scope.insert(
        CvScreening(
            application_id=application_id, decision=decision, reason="Because.", created_at=at
        )
    )


def test_the_whole_product_is_counted() -> None:
    async def check() -> None:
        now = datetime.now(UTC)
        async with api(owner_emails=frozenset({OWNER})) as (client, db):
            owner = await _hr(db, OWNER, verified=True, joined=now)
            await _hr(db, "new@bluepeak.test", verified=False, joined=now)
            veteran = await _hr(
                db, "old@northwind.test", verified=True, joined=now - timedelta(days=40)
            )

            await _opening(owner, JobStatus.DRAFT)
            mine = await _opening(owner, JobStatus.OPEN)
            theirs = await _opening(veteran, JobStatus.OPEN)
            await _opening(veteran, JobStatus.CLOSED, archived=True)

            await _cv(owner, mine, "today", uploaded=now)
            await _cv(veteran, theirs, "failed", uploaded=now, status=ApplicationStatus.FAILED)
            retried = await _cv(veteran, theirs, "retried", uploaded=now - timedelta(days=10))
            old = await _cv(veteran, theirs, "old", uploaded=now - timedelta(days=40))

            # Rejected, then passed on a retry: it counts once, as a pass.
            await _screened(veteran, retried, ScreeningDecision.REJECT, at=now - timedelta(days=9))
            await _screened(veteran, retried, ScreeningDecision.PASS, at=now - timedelta(days=8))
            await _screened(veteran, old, ScreeningDecision.REVIEW, at=now - timedelta(days=40))

            signed_in = await client.post("/auth/login", json={"email": OWNER, "password": PHRASE})
            assert signed_in.status_code == HTTPStatus.NO_CONTENT

            response = await client.get("/admin/overview")

            assert response.status_code == HTTPStatus.OK
            body = response.json()
            assert body["hrUsers"] == {
                "total": 3,
                "verified": 2,
                "newLast7Days": 2,
                "newLast30Days": 2,
            }
            assert body["openings"] == {
                "total": 4,
                # Every status, the empty one included.
                "byStatus": {"DRAFT": 1, "OPEN": 2, "HOLD": 0, "CLOSED": 1},
                "archived": 1,
            }
            assert body["screenings"] == {"PASS": 1, "REJECT": 0, "REVIEW": 1}

            cvs = body["cvs"]
            assert (cvs["total"], cvs["newLast7Days"], cvs["newLast30Days"], cvs["failed"]) == (
                4,
                2,
                3,
                1,
            )
            per_day = {entry["day"]: entry["count"] for entry in cvs["perDay"]}
            today = now.date()
            # Thirty days ending today, oldest first, a zero for each quiet one.
            assert list(per_day) == [
                (today - timedelta(days=offset)).isoformat() for offset in range(29, -1, -1)
            ]
            assert per_day[today.isoformat()] == 2
            assert per_day[(today - timedelta(days=10)).isoformat()] == 1
            assert sum(per_day.values()) == 3

    asyncio.run(check())


def test_an_empty_product_is_all_zeros() -> None:
    """Every key present when nothing exists — a dashboard's first day, and the
    one a missing key would break."""

    async def check() -> None:
        async with api(owner_emails=frozenset({OWNER})) as (client, db):
            await register_hr(db, OWNER, PHRASE)
            await client.post("/auth/login", json={"email": OWNER, "password": PHRASE})

            body = (await client.get("/admin/overview")).json()

            assert body["openings"]["byStatus"] == {status: 0 for status in JobStatus}
            assert body["screenings"] == {decision: 0 for decision in ScreeningDecision}
            assert len(body["cvs"]["perDay"]) == 30
            assert body["cvs"]["perDay"][-1] == {
                "day": datetime.now(UTC).date().isoformat(),
                "count": 0,
            }

    asyncio.run(check())
