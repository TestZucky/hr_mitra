"""Watching the pipeline from outside it (T28.3).

Every other metric in this product is recorded by the code doing the work: a
request counts itself, a task counts itself, a model call counts itself. **None
of them can report work that never started.** A worker that is not running
raises no errors and finishes no tasks — it is silent, and silence looks exactly
like a quiet afternoon.

So this asks the database instead, on a timer, and publishes what it finds. It
is the only measurement here that says something about work *not* happening,
which makes it the one an alert about a dead worker can be written against.
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.metrics import record_backlog
from app.features.applications import repository

logger = logging.getLogger(__name__)

# What this event is called in the log. Never reword one in use.
BACKLOG_UNREADABLE = "backlog.unreadable"

# Often enough that an alert with a ten-minute window has twenty readings to
# fire on, rarely enough that the query is noise beside the traffic. It is one
# grouped count over an indexed column.
INTERVAL_SECONDS = 30.0


async def measure_once(session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Read the backlog and publish it. One session, opened and closed here.

    A failure is logged and swallowed. **A database blip must not stop the
    loop**: the next reading is thirty seconds away, and a monitor that dies of
    the thing it is meant to notice is worse than one that misses a tick — the
    gauge simply goes stale, which is itself visible.
    """
    try:
        async with session_factory() as db:
            for stuck in await repository.backlog(db):
                record_backlog(stuck.state, stuck.waiting, stuck.oldest_seconds)
    except Exception as exc:  # a monitor must outlive what it is watching
        logger.warning(
            "could not read the screening backlog",
            extra={"event": BACKLOG_UNREADABLE, "err": str(exc)},
        )


async def watch_backlog(
    session_factory: async_sessionmaker[AsyncSession],
    interval_seconds: float = INTERVAL_SECONDS,
) -> None:
    """Measure, wait, repeat, until cancelled.

    Started by the API's lifespan rather than by the worker, on purpose: the
    worker is the thing being watched, and a monitor that dies with its subject
    reports nothing at the moment it matters most.
    """
    while True:
        await measure_once(session_factory)
        await asyncio.sleep(interval_seconds)


@contextlib.asynccontextmanager
async def watching(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[None]:
    """Run the loop for as long as the block lasts, and stop it afterwards.

    Cancelled rather than asked to stop: it spends its life asleep, and an
    orderly shutdown of a sleeping loop is a cancellation.
    """
    task = asyncio.create_task(watch_backlog(session_factory))
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
