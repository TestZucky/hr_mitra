"""`GET /admin/hr-users` — every HR, with their counts (T41.3).

What is worth protecting: every HR is listed newest first and paged without
repeats, each row's counts are that HR's own, an HR with nothing has zeros and
no "last active" rather than a missing row, and **a row carries the address
and the counts, nothing more** — no name, no company, nothing of a candidate's.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any

import pytest

from app.core.ownership import Scope
from app.features.applications.model import Application
from app.features.audit_logs.model import AuditLog
from app.features.jobs.model import Job
from tests.database import PHRASE, api, prepare_test_database, register_hr

OWNER = "owner@hrmitra.test"
BUSY = "busy@northwind.test"
IDLE = "idle@bluepeak.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_every_hr_is_listed_newest_first_with_their_own_counts() -> None:
    async def check() -> None:
        async with api(owner_emails=frozenset({OWNER})) as (client, db):
            # Registered in this order, so newest first is the reverse.
            await register_hr(db, OWNER, PHRASE)
            busy = Scope(db, await register_hr(db, BUSY, PHRASE))
            await register_hr(db, IDLE, PHRASE, verified=False)

            first = await busy.insert(Job(title="Backend", description="Python."))
            second = await busy.insert(Job(title="Frontend", description="React."))
            for number, job in enumerate([first, first, second]):
                await busy.insert(
                    Application(
                        job_id=job.id, cv_file_name=f"{number}.pdf", cv_content_hash=str(number)
                    )
                )
            active_at = datetime.now(UTC) - timedelta(days=3)
            db.add(AuditLog(action="job.created", hr_user_id=busy.hr_user_id, created_at=active_at))
            await db.flush()

            signed_in = await client.post("/auth/login", json={"email": OWNER, "password": PHRASE})
            assert signed_in.status_code == HTTPStatus.NO_CONTENT

            page = (await client.get("/admin/hr-users?limit=2")).json()
            rest = (await client.get(f"/admin/hr-users?limit=2&cursor={page['nextCursor']}")).json()

            assert [row["email"] for row in page["items"]] == [IDLE, BUSY]
            assert [row["email"] for row in rest["items"]] == [OWNER]
            assert rest["nextCursor"] is None

            idle, busy_row = page["items"]
            assert set(idle) == {
                "id",
                "email",
                "signedUpAt",
                "verified",
                "openings",
                "cvs",
                "lastActiveAt",
            }
            assert (idle["verified"], idle["openings"], idle["cvs"], idle["lastActiveAt"]) == (
                False,
                0,
                0,
                None,
            )
            assert (busy_row["verified"], busy_row["openings"], busy_row["cvs"]) == (True, 2, 3)
            assert datetime.fromisoformat(busy_row["lastActiveAt"]) == active_at
            # Signing in is recorded, so the owner has been active just now.
            owner_row: dict[str, Any] = rest["items"][0]
            assert owner_row["lastActiveAt"] is not None

    asyncio.run(check())
