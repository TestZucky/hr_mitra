"""Every query and write against `task_runs`. The ORM does not leave this file.

**Nothing here is scoped to an HR.** A task is a fact about the system, like
the backlog `applications` reports, and the only reader is the owner (T42).
Timestamps come from the database's clock, so the API, the worker and the
scheduler cannot disagree about when something happened.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any, cast
from uuid import UUID

from sqlalchemy import CursorResult, case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.task_runs.model import TaskRun, TaskState


async def record_sent(
    db: AsyncSession,
    *,
    task_id: str,
    task_name: str,
    subject_id: UUID | None,
    hr_user_id: UUID | None,
) -> None:
    """A new row, QUEUED. **Never overwrites**: a worker can take a message
    before the sender's write lands, and whatever it has recorded since is
    further along than "queued"."""
    await db.execute(
        insert(TaskRun)
        .values(
            task_id=task_id,
            task_name=task_name,
            subject_id=subject_id,
            hr_user_id=hr_user_id,
            state=TaskState.QUEUED,
            queued_at=func.now(),
        )
        .on_conflict_do_nothing(index_elements=[TaskRun.task_id])
    )


async def record_started(
    db: AsyncSession,
    *,
    task_id: str,
    task_name: str,
    subject_id: UUID | None,
    hr_user_id: UUID | None,
    attempt: int,
) -> None:
    """RUNNING, on attempt `attempt`, with whatever the last attempt left
    cleared. Inserts the row if the send was never recorded — the purge, or a
    sender whose write failed — so a task is never missing from the table just
    because it did not start in the API."""
    statement = insert(TaskRun).values(
        task_id=task_id,
        task_name=task_name,
        subject_id=subject_id,
        hr_user_id=hr_user_id,
        state=TaskState.RUNNING,
        attempt=attempt,
        started_at=func.now(),
    )
    await db.execute(
        statement.on_conflict_do_update(
            index_elements=[TaskRun.task_id],
            set_={
                "state": TaskState.RUNNING,
                "attempt": statement.excluded.attempt,
                "started_at": func.now(),
                "finished_at": None,
                "duration_ms": None,
                "error_type": None,
                "updated_at": func.now(),
            },
        )
    )


async def record_success(db: AsyncSession, *, task_id: str, duration_ms: int) -> None:
    """SUCCEEDED, and finished."""
    await db.execute(
        update(TaskRun)
        .where(TaskRun.task_id == task_id)
        .values(
            state=TaskState.SUCCEEDED,
            duration_ms=duration_ms,
            error_type=None,
            finished_at=func.now(),
            updated_at=func.now(),
        )
    )


async def record_failure(
    db: AsyncSession,
    *,
    task_id: str,
    attempts_allowed: int,
    duration_ms: int,
    error_type: str,
) -> None:
    """RETRYING while the attempt recorded at its start is below
    `attempts_allowed`, FAILED and finished once it is not — pass 1 for a task
    that is not retried.

    **Decided from the row, not from the message.** The retry middleware bumps
    the message's `_retries` label in place, and taskiq runs `on_error` hooks
    in reverse order, so what the message says by the time this is called
    depends on where each middleware was registered. The attempt the row was
    given when the task started does not.
    """
    final = TaskRun.attempt >= attempts_allowed
    await db.execute(
        update(TaskRun)
        .where(TaskRun.task_id == task_id)
        .values(
            state=case((final, TaskState.FAILED), else_=TaskState.RETRYING),
            duration_ms=duration_ms,
            error_type=error_type,
            # A task waiting to retry has not finished.
            finished_at=case((final, func.now()), else_=None),
            updated_at=func.now(),
        )
    )


async def delete_older_than(db: AsyncSession, cutoff: datetime, batch: int) -> int:
    """Delete up to `batch` rows created before `cutoff`, oldest first, and
    say how many went. The caller repeats until none do, so one run is a few
    short statements rather than one long one."""
    oldest = select(TaskRun.id).where(TaskRun.created_at < cutoff).order_by(TaskRun.id).limit(batch)
    removed = await db.execute(delete(TaskRun).where(TaskRun.id.in_(oldest)))
    # A DELETE returns a `CursorResult`; `sessions.repository` says why the cast.
    return cast("CursorResult[Any]", removed).rowcount


async def outcomes_since(db: AsyncSession, window: timedelta) -> list[tuple[str, int, int, int]]:
    """Per task name, over the last `window`: how many succeeded, how many
    failed for good, and how many needed more than one attempt. One grouped
    query over the `created_at` index."""
    rows = await db.execute(
        select(
            TaskRun.task_name,
            func.count().filter(TaskRun.state == TaskState.SUCCEEDED),
            func.count().filter(TaskRun.state == TaskState.FAILED),
            func.count().filter(TaskRun.attempt > 1),
        )
        .where(TaskRun.created_at >= func.now() - window)
        .group_by(TaskRun.task_name)
        .order_by(TaskRun.task_name)
    )
    return [(str(name), int(ok), int(failed), int(retried)) for name, ok, failed, retried in rows]


async def newest_page(
    db: AsyncSession,
    *,
    task_name: str | None,
    state: TaskState | None,
    stuck_after: timedelta,
    after: int | None,
    limit: int,
) -> Sequence[tuple[TaskRun, bool]]:
    """Tasks newest first, each with whether it is stuck: RUNNING for longer
    than `stuck_after` by the database's clock. Keyset on `id`."""
    stuck = (TaskRun.state == TaskState.RUNNING) & (TaskRun.started_at < func.now() - stuck_after)
    statement = select(TaskRun, stuck).order_by(TaskRun.id.desc()).limit(limit)
    if task_name is not None:
        statement = statement.where(TaskRun.task_name == task_name)
    if state is not None:
        statement = statement.where(TaskRun.state == state)
    if after is not None:
        statement = statement.where(TaskRun.id < after)
    rows = await db.execute(statement)
    return [(run, bool(is_stuck)) for run, is_stuck in rows.all()]
