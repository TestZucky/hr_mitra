"""The queue's history, written as it works (T42.1, D20).

What is worth protecting: a task is recorded when it is sent, and its row
follows it through every attempt to how it ended, a retry is RETRYING and not
yet finished, the last failure is FAILED for good. A task nobody recorded
sending still appears once it runs. **Recording never stops a task**: a write
that fails is counted and the task goes on. And the history is trimmed after
30 days.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from taskiq import TaskiqMessage, TaskiqResult

from app.core.documents import PDF_TYPE
from app.core.metrics import task_run_record_failures
from app.core.queue import MAX_ATTEMPTS
from app.features.applications.screening import SCREENING_TASK
from app.features.retention.tasks import PURGE_TASK
from app.features.task_runs import service
from app.features.task_runs.middleware import TaskRunMiddleware
from app.features.task_runs.model import TaskRun, TaskState
from tests.database import (
    PHRASE,
    TEST_DATABASE_URL,
    api,
    post_open_job,
    prepare_test_database,
    register_hr,
)

A_JOB = {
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


@asynccontextmanager
async def recording() -> AsyncIterator[tuple[TaskRunMiddleware, AsyncSession, UUID]]:
    """The middleware on a real database, an HR for its rows to belong to, and
    a session to read them back. The middleware commits, as it does on the
    worker, so this cleans up after itself rather than rolling back."""
    engine = create_async_engine(TEST_DATABASE_URL)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions() as db:
            hr_user_id = await register_hr(db, f"{uuid4().hex}@northwind.test", PHRASE)
            await db.commit()
            try:
                yield TaskRunMiddleware(lambda: sessions), db, hr_user_id
            finally:
                await db.execute(text("DELETE FROM hr_users WHERE id = :id"), {"id": hr_user_id})
                await db.execute(text("DELETE FROM task_runs"))
                await db.commit()
    finally:
        await engine.dispose()


def _message(
    task_name: str, kwargs: dict[str, str] | None = None, *, retries: int = 0
) -> TaskiqMessage:
    labels = {"_retries": str(retries)} if retries else {}
    return TaskiqMessage(
        task_id="task-1", task_name=task_name, labels=labels, args=[], kwargs=kwargs or {}
    )


def _result(*, failed: bool = False, seconds: float = 1.5) -> TaskiqResult[object]:
    return TaskiqResult(is_err=failed, return_value=None, execution_time=seconds, log=None)


async def _row(db: AsyncSession) -> TaskRun:
    db.expire_all()  # written by the middleware's own sessions since
    return (await db.scalars(select(TaskRun))).one()


def test_a_task_that_succeeds_on_its_second_attempt() -> None:
    async def check() -> None:
        async with recording() as (middleware, db, hr_user_id):
            application_id = str(uuid4())
            about = {"application_id": application_id, "hr_user_id": str(hr_user_id)}

            await middleware.pre_send(_message(SCREENING_TASK, about))
            sent = await _row(db)
            assert (sent.state, sent.subject_id, sent.hr_user_id) == (
                TaskState.QUEUED,
                UUID(application_id),
                hr_user_id,
            )
            assert sent.queued_at is not None

            first = _message(SCREENING_TASK, about)
            await middleware.pre_execute(first)
            await middleware.on_error(first, _result(failed=True), TimeoutError())
            waiting = await _row(db)
            assert (waiting.state, waiting.attempt, waiting.error_type) == (
                TaskState.RETRYING,
                1,
                "TimeoutError",
            )
            # Waiting to retry is not finished.
            assert waiting.finished_at is None

            second = _message(SCREENING_TASK, about, retries=1)
            await middleware.pre_execute(second)
            running = await _row(db)
            assert (running.state, running.attempt, running.error_type) == (
                TaskState.RUNNING,
                2,
                None,
            )

            await middleware.post_execute(second, _result(seconds=2.25))
            done = await _row(db)
            assert (done.state, done.duration_ms) == (TaskState.SUCCEEDED, 2250)
            assert done.finished_at is not None

    asyncio.run(check())


def test_the_last_failure_is_final() -> None:
    async def check() -> None:
        async with recording() as (middleware, db, hr_user_id):
            last = _message(
                SCREENING_TASK, {"hr_user_id": str(hr_user_id)}, retries=MAX_ATTEMPTS - 1
            )
            await middleware.pre_execute(last)
            await middleware.on_error(last, _result(failed=True), ValueError("quotes the CV"))
            # Called for a failure too, after `on_error`; it must not undo it.
            await middleware.post_execute(last, _result(failed=True))

            failed = await _row(db)
            assert (failed.state, failed.attempt, failed.error_type) == (
                TaskState.FAILED,
                MAX_ATTEMPTS,
                "ValueError",
            )
            assert failed.finished_at is not None

    asyncio.run(check())


def test_the_retry_middleware_counting_first_does_not_make_a_retry_look_final() -> None:
    """taskiq runs `on_error` hooks in reverse, so the retry middleware has
    already bumped `_retries` on this very message by the time this one runs.
    Found by running a real worker: attempt 2 of 3 was written FAILED."""

    async def check() -> None:
        async with recording() as (middleware, db, hr_user_id):
            second = _message(SCREENING_TASK, {"hr_user_id": str(hr_user_id)}, retries=1)
            await middleware.pre_execute(second)
            second.labels["_retries"] = 2  # what `SmartRetryMiddleware.on_error` leaves

            await middleware.on_error(second, _result(failed=True), TimeoutError())

            row = await _row(db)
            assert (row.state, row.attempt) == (TaskState.RETRYING, 2)

    asyncio.run(check())


def test_a_task_nobody_recorded_sending_appears_when_it_runs() -> None:
    """The purge is sent by the scheduler, which records nothing."""

    async def check() -> None:
        async with recording() as (middleware, db, _):
            await middleware.pre_execute(_message(PURGE_TASK))

            row = await _row(db)
            assert (row.state, row.subject_id, row.hr_user_id, row.queued_at) == (
                TaskState.RUNNING,
                None,
                None,
                None,
            )
            assert row.started_at is not None

    asyncio.run(check())


def test_a_history_that_cannot_be_written_does_not_stop_the_task() -> None:
    async def check() -> None:
        # Nothing listens on port 1.
        engine = create_async_engine("postgresql+asyncpg://nobody:nothing@127.0.0.1:1/none")
        middleware = TaskRunMiddleware(lambda: async_sessionmaker(engine))
        failures = task_run_record_failures.labels(stage="started")
        before = failures._value.get()
        message = _message(PURGE_TASK)

        try:
            assert await middleware.pre_execute(message) is message
        finally:
            await engine.dispose()

        assert failures._value.get() == before + 1

    asyncio.run(check())


def test_uploading_a_cv_records_its_task_as_queued() -> None:
    """The API's half, end to end: the send happens after the request commits."""

    async def check() -> None:
        async with api() as (client, db):
            await register_hr(db, "asha@northwind.test", PHRASE)
            signed_in = await client.post(
                "/auth/login", json={"email": "asha@northwind.test", "password": PHRASE}
            )
            assert signed_in.status_code == HTTPStatus.NO_CONTENT
            job = await post_open_job(client, A_JOB)
            uploaded = await client.post(
                f"/jobs/{job.json()['id']}/applications",
                files=[("files", ("priya.pdf", b"%PDF-1.7 a CV\n%%EOF", PDF_TYPE))],
            )
            assert uploaded.status_code == HTTPStatus.ACCEPTED
            application_id = uploaded.json()["accepted"][0]["applicationId"]

            rows = (
                await db.scalars(select(TaskRun).where(TaskRun.task_name == SCREENING_TASK))
            ).all()
            assert [(row.state, str(row.subject_id)) for row in rows] == [
                (TaskState.QUEUED, application_id)
            ]

    asyncio.run(check())


def test_the_history_is_kept_thirty_days() -> None:
    async def check() -> None:
        async with recording() as (middleware, db, _):
            for task_id in ("old", "recent"):
                await middleware.pre_execute(
                    TaskiqMessage(
                        task_id=task_id, task_name=PURGE_TASK, labels={}, args=[], kwargs={}
                    )
                )
            await db.execute(
                text(
                    "UPDATE task_runs SET created_at = now() - interval '31 days'"
                    " WHERE task_id = 'old'"
                )
            )
            await db.commit()

            removed = await service.purge(db, datetime.now(UTC) + timedelta(minutes=1))
            await db.commit()

            assert removed == 1
            assert (await db.scalars(select(TaskRun.task_id))).all() == ["recent"]

    asyncio.run(check())
