"""The rules about the task history: how long it is kept, and what counts as stuck."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.queue import RECLAIM_AFTER_MS
from app.features.task_runs import repository
from app.features.task_runs.model import TaskState

# Long enough to look back over a month's trouble, short enough that the table
# stays small (D20).
RETENTION_DAYS = 30

BATCH = 1000

# RUNNING for longer than this is **stuck** (T42). The queue's own reclaim
# window: no honest attempt takes this long, and past it the message is handed
# to another worker — so a row still RUNNING is one whose worker died, or one
# the reclaim did not reach, the case T28.3's alert pages on.
STUCK_AFTER = timedelta(milliseconds=RECLAIM_AFTER_MS)

# The window the owner's per-task outcome counts cover.
OUTCOME_WINDOW = timedelta(hours=24)


async def purge(db: AsyncSession, now: datetime) -> int:
    """Delete every row older than `RETENTION_DAYS`, a batch at a time, and say
    how many went. Run by T30's nightly purge, in its transaction."""
    cutoff = now - timedelta(days=RETENTION_DAYS)
    removed = 0
    while deleted := await repository.delete_older_than(db, cutoff, BATCH):
        removed += deleted
    return removed


@dataclass(frozen=True, slots=True)
class Outcomes:
    """One task's last 24 hours."""

    task_name: str
    succeeded: int
    failed: int
    # Needed more than one attempt, however it ended.
    retried: int


async def recent_outcomes(db: AsyncSession) -> list[Outcomes]:
    return [Outcomes(*row) for row in await repository.outcomes_since(db, OUTCOME_WINDOW)]


@dataclass(frozen=True, slots=True)
class Run:
    """One task as the owner sees it."""

    id: int
    task_name: str
    subject_id: UUID | None
    hr_user_id: UUID | None
    state: TaskState
    attempt: int
    queued_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    error_type: str | None
    stuck: bool


async def runs_page(
    db: AsyncSession,
    *,
    task_name: str | None,
    state: TaskState | None,
    after: int | None,
    limit: int,
) -> tuple[list[Run], int | None]:
    """A page of tasks, newest first, and the cursor for the next — one row
    more is asked for only to learn whether there is another page."""
    found = await repository.newest_page(
        db, task_name=task_name, state=state, stuck_after=STUCK_AFTER, after=after, limit=limit + 1
    )
    page = [
        Run(
            id=run.id,
            task_name=run.task_name,
            subject_id=run.subject_id,
            hr_user_id=run.hr_user_id,
            state=TaskState(run.state),
            attempt=run.attempt,
            queued_at=run.queued_at,
            started_at=run.started_at,
            finished_at=run.finished_at,
            duration_ms=run.duration_ms,
            error_type=run.error_type,
            stuck=stuck,
        )
        for run, stuck in found[:limit]
    ]
    return page, page[-1].id if len(found) > limit else None
