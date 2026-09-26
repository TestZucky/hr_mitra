"""Forgetting what the product no longer has a reason to hold (T30.1).

Two sweeps, run together because they answer the same question at different
tables: what is past its time?

**Sessions are deleted; candidates are forgotten.** An expired session is
already useless to everybody, so the row goes. An application is not — the HR's
record that they screened somebody, and what the engine concluded, is theirs
and stays. What goes is the person: the CV file, the fields that say who they
were, **and the CV's own words where the screening quoted them**. After a purge
the row still reads "a candidate was screened on this date and rejected", which
is true, and says nothing about whom.

**The personal data is in two tables, not one.** `cv_screenings` holds the
quotes the model copied out of the CV as its evidence, and a `reason` written
about the person — so a purge that only touched `applications` would leave the
candidate's own words behind in the row beside it. That is what this missed
when it first shipped.

**Neither sweep is scoped to an HR.** Retention is a fact about the system
rather than an action on somebody's behalf, which is exactly why it runs on the
worker and is reachable from no request.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import ObjectStore
from app.features.applications import repository as applications
from app.features.cv_screenings import repository as cv_screenings
from app.features.interviews import service as interviews
from app.features.sessions import repository as sessions
from app.features.task_runs import service as task_runs

logger = logging.getLogger(__name__)

# How many applications one run will forget. A first purge over a backlog
# should be several passes rather than one transaction holding every row in the
# table — the job runs daily and catches up in a few days, which is soon enough
# for a period measured in months.
BATCH = 500


@dataclass(frozen=True)
class Purged:
    """What one run removed, for the log line and for the caller."""

    sessions: int
    candidates: int
    # Queue history past its 30 days (T42.1). Not personal data, but a table
    # nothing trims only grows.
    task_runs: int


async def purge(
    db: AsyncSession, store: ObjectStore, *, retention_days: int, now: datetime | None = None
) -> Purged:
    """Run both sweeps and say what they removed.

    `now` is for tests, which cannot wait six months to watch a row expire.
    """
    at = now or datetime.now(UTC)
    expired = await sessions.delete_expired(db, at)
    candidates = await _forget_candidates(db, store, at - timedelta(days=retention_days))
    old_task_runs = await task_runs.purge(db, at)

    logger.info(
        "retention swept",
        extra={
            "event": "retention.swept",
            "sessions": expired,
            "candidates": candidates,
            "taskRuns": old_task_runs,
            "retentionDays": retention_days,
        },
    )
    return Purged(sessions=expired, candidates=candidates, task_runs=old_task_runs)


async def _forget_candidates(db: AsyncSession, store: ObjectStore, cutoff: datetime) -> int:
    """Remove the CV and the person behind every application older than `cutoff`.

    **The file goes before the row does, on purpose.** The two cannot be made
    atomic — one is in a bucket and the other in a transaction — so the order
    decides what a crash leaves behind. This way it leaves a row that still
    names a file that is already deleted, which the next run selects again and
    finishes; the other way round it would leave a file with nothing left
    pointing at it, which nothing would ever find and no one could answer an
    erasure request about.

    Deleting an object twice is a success (`ObjectStore.delete`), which is what
    makes finishing the interrupted row cost nothing.
    """
    due = await applications.due_for_purge(db, cutoff, BATCH)

    # **Before the rows are nulled, while they can still be found.** The
    # screenings are reached through the application ids, and the ids do not
    # change — but doing it first keeps the whole sweep in one direction: every
    # step leaves less of the candidate than the last.
    await cv_screenings.forget_candidate_in(db, [application.id for application in due])
    # Their interviews too (D21): the recording of their voice, and what they said.
    await interviews.forget_for(db, store, [application.id for application in due])

    for application in due:
        # Narrowed for the type checker; `due_for_purge` selects on it being set.
        if application.cv_storage_uri is not None:
            await store.delete(name=application.cv_storage_uri)

        application.cv_storage_uri = None
        application.candidate_name = None
        application.candidate_email = None
        application.candidate_phone_number = None
        application.cv_parsed_text = None
        application.cv_parsed_data = None

    await db.flush()
    return len(due)
