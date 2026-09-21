"""PostgreSQL access: the engine, one session per request, and the readiness check.

Schema is never created or migrated from here, on start or anywhere else:
several instances starting at once would race each other, and one bad migration
would stop every one of them from booting.
"""

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.health import ReadinessCheck

# Each instance keeps its own pool, and Cloud SQL caps total connections, so a
# small pool per instance leaves room for the worker and for migrations. Raise
# it when a measured workload asks for it, not in advance.
POOL_SIZE = 5
MAX_OVERFLOW = 5

# Connecting should be quick on a local network. Past this the database counts
# as unreachable, so readiness fails fast instead of requests piling up on it.
CONNECT_TIMEOUT_SECONDS = 5.0

# Enforced by the server, so the database cancels a runaway query even when the
# client has already given up. Generous for V1: no request should come close.
STATEMENT_TIMEOUT_SECONDS = 10.0

# A pooled connection older than this is closed rather than reused: Cloud SQL
# and the proxies in front of it drop idle connections, and a stale one would
# otherwise surface as a failed request.
POOL_RECYCLE_SECONDS = 1800


class Base(DeclarativeBase):
    """Declarative base for every model. Alembic autogenerates from its metadata.

    Models arrive in T04.2, so nothing subclasses it yet — which is why the
    first `make migrate` creates only Alembic's own version table.
    """


def create_database_engine(database_url: str) -> AsyncEngine:
    """Build the connection pool. Cheap and synchronous — it connects on first use."""
    return create_async_engine(
        database_url,
        pool_size=POOL_SIZE,
        max_overflow=MAX_OVERFLOW,
        pool_recycle=POOL_RECYCLE_SECONDS,
        # Costs one round trip per checkout and turns a dropped connection into
        # a retry instead of an error the user sees.
        pool_pre_ping=True,
        # asyncpg-specific, which is why config only accepts that driver.
        connect_args={
            "timeout": CONNECT_TIMEOUT_SECONDS,
            "server_settings": {
                "statement_timeout": str(int(STATEMENT_TIMEOUT_SECONDS * 1000)),
                # Names this app in pg_stat_activity, so a session holding a
                # lock can be traced back to the API rather than to a worker.
                "application_name": "hr-mitra-api",
            },
        },
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Sessions that keep their attributes readable after commit.

    `expire_on_commit=False` matters more here than in a sync app: an expired
    attribute is reloaded on access, and under asyncio that read would raise
    rather than quietly issue a query.
    """
    return async_sessionmaker(engine, expire_on_commit=False)


async def db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One session per request, committed or rolled back in this one place.

    Route handlers and services never commit. The request either succeeds and
    all of its writes land together, or it fails and none of them do — so a
    half-applied request is not a state the database can end up in.

    Depend on it with `session: Annotated[AsyncSession, Depends(db_session)]`.
    """
    session_factory: async_sessionmaker[AsyncSession] = request.app.state.db_session_factory
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        await session.commit()


def database_readiness_check(engine: AsyncEngine) -> ReadinessCheck:
    """A check for `/health/ready`: can this instance reach the database at all?

    Deliberately not part of `/health/live` — a database blip must not restart
    every instance at once.
    """

    async def check_database() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    return check_database
