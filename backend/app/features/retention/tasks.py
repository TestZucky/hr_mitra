"""The purge, on the worker (T30.1).

Glue, like every other task here: a session of its own, the store the process
owns, and the service call that holds the rules. **No `Scope`**, unlike the
other two — there is no caller, and retention is not done on anybody's behalf.
That is also what keeps it off the API: nothing reachable from a request can
reach across tenants, and this has to.

`app/scheduler.py` is what fires it. The schedule lives there rather than as a
label here, because reading labels means loading the worker's broker into the
scheduler process — and building that broker opens a metrics port, which would
make the scheduler claim to be the worker.
"""

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.storage import ObjectStore
from app.features.retention import service

# What the schedule in `app/scheduler.py` names. The two have to agree, and a
# test holds them to it — a renamed task with an unrenamed schedule is a job
# that silently never runs.
PURGE_TASK = "retention.purge"


def purge_task(
    session_factory: async_sessionmaker[AsyncSession],
    store: ObjectStore,
    retention_days: int,
) -> Callable[[], Awaitable[None]]:
    """Build the task that forgets what is past its retention period."""

    async def purge_expired_data() -> None:
        async with session_factory() as session:
            await service.purge(session, store, retention_days=retention_days)
            # The task is the unit of work, the way a request is for the API.
            await session.commit()

    return purge_expired_data
