"""The rules about the task history: how long it is kept."""

from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.task_runs import repository

# Long enough to look back over a month's trouble, short enough that the table
# stays small (D20).
RETENTION_DAYS = 30

BATCH = 1000


async def purge(db: AsyncSession, now: datetime) -> int:
    """Delete every row older than `RETENTION_DAYS`, a batch at a time, and say
    how many went. Run by T30's nightly purge, in its transaction."""
    cutoff = now - timedelta(days=RETENTION_DAYS)
    removed = 0
    while deleted := await repository.delete_older_than(db, cutoff, BATCH):
        removed += deleted
    return removed
