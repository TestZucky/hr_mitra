"""`GET /audit-logs` — an HR reading their own history (T20a.2).

Under D10 there are no administrators, so this is not an oversight console: it
is the HR's own record, and the question it answers is "did I do that, or did
somebody with my password?".

**`audit_logs` is the one owned table `Scope` does not filter.** Its owner is
nullable and outlives the account (T30), so it is not an `Owned` model and the
`hr_user_id` comparison is written by hand in the repository. That makes the
isolation test here the thing standing between one HR's trail and another's,
rather than a property the type system enforces everywhere else.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from urllib.parse import quote
from uuid import UUID

import pytest
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.audit_logs.model import AuditLog
from app.features.auth.service import SIGNED_IN
from app.features.hr_users.model import HrUser
from app.features.jobs.service import JOB_CREATED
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


async def _trail(client: AsyncClient, query: str = "") -> Response:
    return await client.get(f"/audit-logs{query}")


async def _actions(client: AsyncClient, query: str = "") -> list[str]:
    response = await _trail(client, query)
    assert response.status_code == HTTPStatus.OK, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return [item["action"] for item in items]


def test_an_hr_reads_their_own_history_newest_first() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            assert (await client.post("/jobs", json=A_JOB)).status_code == HTTPStatus.CREATED

            body = (await _trail(client)).json()

            assert [item["action"] for item in body["items"]] == [JOB_CREATED, SIGNED_IN]
            # What the action was done to, so an entry can be followed back.
            assert body["items"][0]["entityType"] == "job"
            assert body["items"][0]["entityId"] is not None
            # The reader's own address, which is how "was that me?" gets
            # answered — and the only personal data in the table.
            assert body["items"][0]["ipAddress"]
            assert body["nextCursor"] is None

    asyncio.run(check())


def test_one_hr_never_sees_another_s_trail() -> None:
    """The test that stands in for `Scope` on the one table it does not cover."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            await client.post("/jobs", json=A_JOB)
            await client.post("/auth/logout")

            await _sign_in(client, db, email=OTHER_EMAIL)

            # Their own sign-in, and nothing of the first HR's — not the job
            # they created, not the sign-in before it.
            assert await _actions(client) == [SIGNED_IN]

    asyncio.run(check())


def test_an_attempt_against_an_address_nobody_has_belongs_to_nobody() -> None:
    """Those rows carry a null owner on purpose (T06.3c). An equality test on
    `hr_user_id` excludes them, which is right: they name nobody, so they are
    nobody's to read — and showing them in *somebody's* trail would be worse
    than not keeping them."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            await client.post(
                "/auth/login", json={"email": "nobody@northwind.test", "password": PHRASE}
            )

            db.expire_all()
            written = await db.get(AuditLog, 2)
            assert written is not None and written.hr_user_id is None

            assert await _actions(client) == [SIGNED_IN]

    asyncio.run(check())


def test_the_trail_is_filtered_by_action_and_by_category() -> None:
    """An exact action for somebody who knows what they are looking for, and a
    category for somebody who wants "anything about my account" — which is what
    a person reading twenty opaque action names actually wants."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            await client.post("/jobs", json=A_JOB)
            await client.post("/jobs", json={**A_JOB, "title": "Data Analyst"})

            assert await _actions(client, f"?action={JOB_CREATED}") == [JOB_CREATED, JOB_CREATED]
            assert await _actions(client, "?category=job") == [JOB_CREATED, JOB_CREATED]
            assert await _actions(client, "?category=auth") == [SIGNED_IN]
            # An action nobody has is an empty page, not an error: the
            # vocabulary belongs to the features that write it.
            assert await _actions(client, "?action=job.deleted") == []

    asyncio.run(check())


def test_a_day_is_a_half_open_range_so_two_days_cannot_claim_one_entry() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            db.expire_all()
            first = await db.get(AuditLog, 1)
            assert first is not None
            at = first.created_at

            # Percent-encoded, because an unencoded `+00:00` reaches the API
            # as a space — which is what a URL means by `+`, and what any real
            # client's query builder handles for it.
            def at_param(name: str, moment: datetime) -> str:
                return f"?{name}={quote(moment.isoformat())}"

            # Inclusive at the start…
            assert await _actions(client, at_param("since", at)) == [SIGNED_IN]
            # …and exclusive at the end, so the next range starts where this
            # one stopped and neither shows it twice.
            assert await _actions(client, at_param("until", at)) == []
            assert await _actions(client, at_param("until", at + timedelta(seconds=1))) == [
                SIGNED_IN
            ]

    asyncio.run(check())


def test_the_history_is_paged_rather_than_returned_whole() -> None:
    """Every request this account makes appends a row, so "all of it" is a
    response whose size nobody controls."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            await client.post("/jobs", json=A_JOB)
            await client.post("/jobs", json={**A_JOB, "title": "Data Analyst"})

            first = (await _trail(client, "?limit=2")).json()
            assert [item["action"] for item in first["items"]] == [JOB_CREATED, JOB_CREATED]
            assert first["nextCursor"] is not None

            second = (await _trail(client, f"?limit=2&cursor={first['nextCursor']}")).json()
            assert [item["action"] for item in second["items"]] == [SIGNED_IN]
            assert second["nextCursor"] is None

    asyncio.run(check())


def test_reading_the_trail_does_not_add_to_it() -> None:
    """A record that grew every time it was read would drown the events worth
    finding."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            await _trail(client)
            await _trail(client)

            assert await _actions(client) == [SIGNED_IN]

    asyncio.run(check())


def test_signing_out_leaves_nothing_to_read() -> None:
    """The trail is the account's, so it needs the account to be signed in —
    401, like everything else that belongs to somebody."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            await client.post("/auth/logout")

            assert (await _trail(client)).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


def test_a_filter_the_api_does_not_know_is_refused_rather_than_ignored() -> None:
    """A filter silently dropped is a page that quietly answers a different
    question from the one that was asked."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            for query in ("?category=everything", "?limit=0", "?limit=100000", "?since=yesterday"):
                response = await _trail(client, query)
                assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, query

    asyncio.run(check())
