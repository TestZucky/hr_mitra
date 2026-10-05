"""Rate limits on the endpoints that spend money (T29.2).

Signing in and signing up were limited in T06.3, and those protect the CPU.
These protect a **third party's meter**: an upload stores files and queues model
calls, a retry queues two more, and a job description is read by a model to
extract requirements.

**Screening retry is the one that had nothing at all.** The free allowance (D10)
counts `applications` rows and a retry creates none, so before this it was
bounded neither by the allowance nor by a limit, and each call spent.

The two dimensions are tested where they live: per account against the endpoint,
per IP against `app/core/rate_limit.py` directly, driving thirty requests
through HTTP to watch a second account share a counter would take seconds to say
what one function call says.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.core.errors import TooManyRequestsError
from app.core.rate_limit import Limit, guard
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.rate_limit import SCREENING_RETRY
from app.features.audit_logs.model import AuditLog
from app.features.hr_users.model import HrUser
from tests.database import (
    PHRASE,
    committing_api,
    emptied_redis,
    post_open_job,
    prepare_test_database,
    register_hr,
)

EMAIL = "asha@northwind.test"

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


async def _a_screened_cv(client: AsyncClient, db: AsyncSession) -> UUID:
    created = await post_open_job(client, A_JOB)
    assert created.status_code == HTTPStatus.CREATED

    uploaded = await client.post(
        f"/jobs/{created.json()['id']}/applications",
        files=[("files", ("priya.pdf", b"%PDF-1.7 a CV\n%%EOF", PDF_TYPE))],
    )
    assert uploaded.status_code == HTTPStatus.ACCEPTED
    return UUID(uploaded.json()["accepted"][0]["applicationId"])


async def _mark_screened(db: AsyncSession, application_id: UUID) -> None:
    """Put the row back where a retry is allowed.

    A retry sets the status to UPLOADED for the worker to claim, and asking
    again in that state is a 409 rather than a 429, so without this, a loop
    would be testing the conflict check instead of the limit.
    """
    db.expire_all()
    application = await db.get(Application, application_id)
    assert application is not None
    application.status = ApplicationStatus.SCREENED
    # Read, so not a CV whose credit was given back, which a retry pays for.
    application.cv_parsed_text = "Priya Sharma, Backend Engineer"
    await db.commit()


def test_a_screening_cannot_be_asked_for_over_and_over() -> None:
    """The endpoint that had no bound. Every call past the allowance is two
    model calls bought for nothing, and the allowance cannot see them."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            application_id = await _a_screened_cv(client, db)

            for _ in range(SCREENING_RETRY.per_account):
                await _mark_screened(db, application_id)
                allowed = await client.post(f"/applications/{application_id}/screening/retry")
                assert allowed.status_code == HTTPStatus.ACCEPTED

            await _mark_screened(db, application_id)
            refused = await client.post(f"/applications/{application_id}/screening/retry")

            assert refused.status_code == HTTPStatus.TOO_MANY_REQUESTS
            assert refused.json()["code"] == "TOO_MANY_REQUESTS"
            # Without this a client has nothing to wait for and hammers harder.
            assert int(refused.headers["retry-after"]) >= 1

    asyncio.run(check())


def test_a_refused_retry_does_not_touch_the_row() -> None:
    """The guard runs before anything is read or written, which is what makes a
    blocked caller cost nothing. A row left in UPLOADED would be a screening
    queued by a request that was refused."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            application_id = await _a_screened_cv(client, db)

            for _ in range(SCREENING_RETRY.per_account):
                await _mark_screened(db, application_id)
                await client.post(f"/applications/{application_id}/screening/retry")

            await _mark_screened(db, application_id)
            before = await _audit_rows(db)

            refused = await client.post(f"/applications/{application_id}/screening/retry")

            assert refused.status_code == HTTPStatus.TOO_MANY_REQUESTS
            db.expire_all()
            application = await db.get(Application, application_id)
            assert application is not None
            assert application.status == ApplicationStatus.SCREENED
            assert await _audit_rows(db) == before

    asyncio.run(check())


async def _audit_rows(db: AsyncSession) -> int:
    db.expire_all()
    return (await db.scalars(select(func.count()).select_from(AuditLog))).one()


def test_a_second_account_on_one_machine_still_runs_into_a_wall() -> None:
    """**Why per account is not enough on its own.** Signup is open (D10), so
    another account costs nothing, a limit counted only against the account is
    escaped by making a new one. The per-IP counter is what that runs into.

    Driven against the limiter rather than the endpoint: what is being checked
    is that the two counters are separate and that the looser one still binds.
    """

    async def check() -> None:
        client = await emptied_redis()
        limit = Limit(name="test-both", per_account=2, per_ip=3, window=timedelta(minutes=5))
        ip = "203.0.113.7"

        first, second = uuid4(), uuid4()
        # The first account spends its own allowance exactly.
        for _ in range(limit.per_account):
            await guard(client, limit, hr_user_id=first, ip=ip)

        with pytest.raises(TooManyRequestsError):
            await guard(client, limit, hr_user_id=first, ip=ip)

        # A brand new account starts clean, and gets exactly one request before
        # the machine's own counter, already at two, reaches three.
        await guard(client, limit, hr_user_id=second, ip=ip)

        with pytest.raises(TooManyRequestsError):
            await guard(client, limit, hr_user_id=second, ip=ip)

        await client.aclose()

    asyncio.run(check())


def test_one_account_moving_between_machines_is_still_bounded() -> None:
    """The other direction, and the reason both dimensions exist rather than
    just the IP one: a new address does not reset what the account has spent."""

    async def check() -> None:
        client = await emptied_redis()
        limit = Limit(name="test-account", per_account=2, per_ip=99, window=timedelta(minutes=5))
        hr_user_id = uuid4()

        for index in range(limit.per_account):
            await guard(client, limit, hr_user_id=hr_user_id, ip=f"198.51.100.{index}")

        with pytest.raises(TooManyRequestsError):
            await guard(client, limit, hr_user_id=hr_user_id, ip="198.51.100.200")

        await client.aclose()

    asyncio.run(check())


def test_a_burst_sent_at_once_gets_no_more_than_the_limit() -> None:
    """**The race the counter used to lose.** Checked in one call and counted
    in another, every request of a burst read the same count and all got
    through. Claimed in one step, exactly the allowance does, however many
    arrive together, and the IP is not charged for the ones refused."""

    async def check() -> None:
        client = await emptied_redis()
        limit = Limit(name="test-burst", per_account=3, per_ip=99, window=timedelta(minutes=5))
        hr_user_id = uuid4()

        async def one() -> bool:
            try:
                await guard(client, limit, hr_user_id=hr_user_id, ip="198.51.100.1")
            except TooManyRequestsError:
                return False
            return True

        let_through = await asyncio.gather(*(one() for _ in range(10)))

        assert sum(let_through) == limit.per_account
        assert await client.get("test-burst:ip:198.51.100.1") == str(limit.per_account)
        await client.aclose()

    asyncio.run(check())
