"""The owner's view of the queue (T42.2).

What is worth protecting: `/queue/now` reads the real stream — what is waiting,
what a worker holds, what is filed to retry — and a Redis that cannot be read
is a 503, never a reassuring zero. `/queue/tasks` lists every task newest
first, narrowed by task and state; a task RUNNING past the reclaim window is
**stuck**; and a failed CV carries the reason its HR was shown.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ServiceUnavailableError
from app.core.ownership import Scope
from app.core.queue import CONSUMER_GROUP, SCHEDULE_PREFIX, STREAM_NAME, depth
from app.core.redis import create_redis_client
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.screening import SCREENING_TASK
from app.features.jobs.requirements import EXTRACTION_TASK
from app.features.retention.tasks import PURGE_TASK
from app.features.task_runs.model import TaskRun, TaskState
from tests.database import (
    PHRASE,
    TEST_REDIS_URL,
    Inbox,
    api,
    prepare_test_database,
    register_hr,
    sign_in,
)

OWNER = "owner@hrmitra.test"
HR = "asha@northwind.test"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in_owner(client: Any, db: AsyncSession, inbox: Inbox) -> None:
    await register_hr(db, OWNER, PHRASE)
    await sign_in(client, inbox, OWNER)


def _run(task_name: str, state: TaskState, **fields: Any) -> TaskRun:
    return TaskRun(task_id=fields.pop("task_id"), task_name=task_name, state=state, **fields)


def test_now_reads_the_stream_and_the_last_day() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, owner_emails=frozenset({OWNER})) as (client, db):
            await _sign_in_owner(client, db, inbox)
            redis = create_redis_client(TEST_REDIS_URL)
            try:
                # Three sent, one taken by a worker and not yet acknowledged.
                await redis.xgroup_create(STREAM_NAME, CONSUMER_GROUP, id="0", mkstream=True)
                for number in range(3):
                    await redis.xadd(STREAM_NAME, {"data": str(number)})
                await redis.xreadgroup(CONSUMER_GROUP, "worker-1", {STREAM_NAME: ">"}, count=1)
                # Two failed attempts filed to run again.
                for schedule_id in ("a", "b"):
                    await redis.set(f"{SCHEDULE_PREFIX}:data:{schedule_id}", "{}")
            finally:
                await redis.aclose()

            now = datetime.now(UTC)
            db.add_all(
                [
                    _run(SCREENING_TASK, TaskState.SUCCEEDED, task_id="1"),
                    _run(SCREENING_TASK, TaskState.SUCCEEDED, task_id="2", attempt=2),
                    _run(SCREENING_TASK, TaskState.FAILED, task_id="3", attempt=3),
                    _run(EXTRACTION_TASK, TaskState.SUCCEEDED, task_id="4"),
                    # Older than the window.
                    _run(
                        SCREENING_TASK,
                        TaskState.FAILED,
                        task_id="5",
                        created_at=now - timedelta(days=2),
                    ),
                ]
            )
            await db.flush()

            response = await client.get("/admin/queue/now")

            assert response.status_code == HTTPStatus.OK
            body = response.json()
            assert body["now"] == {"waiting": 2, "running": 1, "scheduledRetries": 2}
            assert body["last24Hours"] == [
                {"task": EXTRACTION_TASK, "succeeded": 1, "failed": 0, "retried": 0},
                {"task": SCREENING_TASK, "succeeded": 2, "failed": 1, "retried": 2},
            ]

    asyncio.run(check())


def test_a_queue_that_cannot_be_read_is_not_reported_empty() -> None:
    async def check() -> None:
        redis = create_redis_client("redis://127.0.0.1:1/0")  # nothing listens on port 1
        try:
            with pytest.raises(ServiceUnavailableError):
                await depth(redis)
        finally:
            await redis.aclose()

    asyncio.run(check())


def test_tasks_are_listed_newest_first_with_stuck_ones_flagged() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, owner_emails=frozenset({OWNER})) as (client, db):
            await _sign_in_owner(client, db, inbox)
            hr_user_id = await register_hr(db, HR, PHRASE)
            reason = "We could not read this CV after several attempts. Try uploading it again."
            failed_cv = await Scope(db, hr_user_id).insert(
                Application(
                    cv_file_name="priya.pdf",
                    cv_content_hash="priya",
                    status=ApplicationStatus.FAILED,
                    failure_reason=reason,
                )
            )
            now = datetime.now(UTC)
            db.add_all(
                [
                    _run(
                        SCREENING_TASK,
                        TaskState.FAILED,
                        task_id="failed",
                        subject_id=failed_cv.id,
                        hr_user_id=hr_user_id,
                        attempt=3,
                        error_type="TimeoutError",
                    ),
                    _run(
                        SCREENING_TASK,
                        TaskState.RUNNING,
                        task_id="stuck",
                        hr_user_id=hr_user_id,
                        started_at=now - timedelta(minutes=20),
                    ),
                    _run(PURGE_TASK, TaskState.RUNNING, task_id="running", started_at=now),
                ]
            )
            await db.flush()

            page = (await client.get("/admin/queue/tasks?limit=2")).json()
            rest = (
                await client.get(f"/admin/queue/tasks?limit=2&cursor={page['nextCursor']}")
            ).json()

            rows: list[dict[str, Any]] = page["items"] + rest["items"]
            assert [row["task"] for row in rows] == [PURGE_TASK, SCREENING_TASK, SCREENING_TASK]
            assert rest["nextCursor"] is None
            purge, stuck, failed = rows
            assert (purge["stuck"], purge["hrEmail"], purge["subjectId"]) == (False, None, None)
            assert (stuck["stuck"], stuck["hrEmail"]) == (True, HR)
            assert failed["state"] == TaskState.FAILED
            assert (failed["errorType"], failed["failureReason"]) == ("TimeoutError", reason)
            assert UUID(failed["subjectId"]) == failed_cv.id

            narrowed = (
                await client.get(f"/admin/queue/tasks?task={SCREENING_TASK}&state=RUNNING")
            ).json()
            assert [row["id"] for row in narrowed["items"]] == [stuck["id"]]

    asyncio.run(check())
