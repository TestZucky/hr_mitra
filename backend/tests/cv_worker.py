"""A database session and two HRs on it, shaped the way the worker has them.

`two_hrs()` in `tests/database.py` yields scopes alone, which is all an
isolation test needs. A worker test also has to read the rows back and to hand
a service the session it commits through — so the session is yielded beside the
scopes rather than reached for through `Scope`, whose whole point is that there
is no other way to run a query.

Here rather than in one of the test modules because both of the ones that drive
a worker step need it (T15.2, T16.1), and a helper copied into the second is
the first thing to drift.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import Scope
from tests.database import register_hr, transaction


@asynccontextmanager
async def worker_session() -> AsyncIterator[tuple[AsyncSession, Scope, Scope]]:
    """`(session, mine, theirs)`, on one rolled-back transaction.

    The addresses are unique per call: these modules commit nothing, but they
    do run many cases against the same database, and a fixed address would
    collide with the case before it.
    """
    async with transaction() as db:
        yield (
            db,
            Scope(db, await register_hr(db, f"mine-{uuid4()}@northwind.test")),
            Scope(db, await register_hr(db, f"theirs-{uuid4()}@bluepeak.test")),
        )
