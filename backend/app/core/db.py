"""PostgreSQL access: the engine, one session per request, the readiness check,
and the declarative base every feature's model is built from.

Schema is never created or migrated from here, on start or anywhere else:
several instances starting at once would race each other, and one bad migration
would stop every one of them from booting.
"""

import secrets
import time
from collections.abc import AsyncIterator
from datetime import datetime
from enum import StrEnum
from typing import ClassVar
from uuid import UUID

from fastapi import BackgroundTasks, Request
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    MetaData,
    Text,
    column,
    func,
    text,
)
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.health import ReadinessCheck

# Each process keeps its own pool, and PostgreSQL caps total connections, so a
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

# A pooled connection older than this is closed rather than reused: a database
# restart or anything between the app and it can drop idle connections, and a stale one would
# otherwise surface as a failed request.
POOL_RECYCLE_SECONDS = 1800


# Without this, PostgreSQL names constraints and indexes for us, and a
# `downgrade()` that has to drop one would be guessing. Every name is derived
# from the table and its columns, so it is the same on every database and
# autogenerate can match an existing constraint to the model that declares it.
CONSTRAINT_NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base for every model. Alembic autogenerates from its metadata.

    A model is only part of that metadata once its module has been imported,
    which is what `app/features/__init__.py` is for.
    """

    metadata = MetaData(naming_convention=CONSTRAINT_NAMING_CONVENTION)

    # The two schema-wide rules, applied by the base class rather than
    # remembered at every column: `timestamptz` everywhere, because a bare
    # `datetime` would otherwise map to `timestamp without time zone` and lose
    # the offset; `text` rather than `varchar`, because a length limit belongs
    # in a column only when it is a real business rule. A column still names its
    # own type when it needs a different one, CITEXT, INET, JSONB.
    type_annotation_map: ClassVar = {
        datetime: DateTime(timezone=True),
        str: Text(),
    }


UUID_VERSION_7 = 0x7
RFC_9562_VARIANT = 0b10
TIMESTAMP_BITS = 48
RANDOM_BITS = 74  # 12 bits of rand_a plus 62 of rand_b


def uuid7() -> UUID:
    """A time-ordered UUID, as specified by RFC 9562 §5.7.

    Primary keys are UUIDs so an id can be generated before the row is written
    and reveals nothing about how many rows exist. Version 7 rather than 4
    because the first 48 bits are the millisecond the id was made: new rows land
    at the right-hand edge of the primary-key index instead of scattering random
    values through it, which is what makes a UUID key expensive.

    Hand-written because `uuid.uuid7` is Python 3.14 and this runs on 3.13.
    Within one millisecond the order is random, not sequential, the RFC's
    optional monotonic counter buys nothing here, where ordering matters for
    index locality and never for correctness.
    """
    timestamp_ms = time.time_ns() // 1_000_000
    random_bits = secrets.randbits(RANDOM_BITS)
    value = (
        (timestamp_ms & (2**TIMESTAMP_BITS - 1)) << 80
        | UUID_VERSION_7 << 76
        | (random_bits >> 62) << 64
        | RFC_9562_VARIANT << 62
        | random_bits & (2**62 - 1)
    )
    return UUID(int=value)


def allowed_values(name: str, values: type[StrEnum]) -> CheckConstraint:
    """A CHECK rather than a native enum type: adding a value to a PostgreSQL
    enum is an `ALTER TYPE` that cannot run in a transaction, while a CHECK is
    dropped and recreated in an ordinary migration.

    Here rather than in one feature's model because every table that has a
    status writes the same constraint, and a feature reaches another feature
    only through its service, never into its model.
    """
    return CheckConstraint(column(name).in_([value.value for value in values]), name=f"{name}_set")


class Owned:
    """`hr_user_id`, the owner of the row, and the whole permission model (D10).

    Declared here rather than on each table so that every owned table spells it
    the same way, and so `Scope` in `app/core/ownership.py` can filter a model
    it knows nothing else about. A table that carries this mixin is a table
    whose rows belong to exactly one HR; `audit_logs` deliberately does not,
    because its owner is nullable and outlives the account.
    """

    # Indexed because PostgreSQL does not index a foreign key for you, and an
    # unindexed one also makes deleting the parent scan the whole child table.
    hr_user_id: Mapped[UUID] = mapped_column(
        # Owned rows are the HR's own data: when the account goes, they go with it.
        ForeignKey("hr_users.id", ondelete="CASCADE"),
        index=True,
    )


class TimestampMixin:
    """`created_at` and `updated_at`, written by the database rather than the app.

    `now()` is the transaction's start time, so every row written by one request
    carries the same timestamp, and a clock-skewed instance cannot date a row in
    the future. `onupdate` is applied by SQLAlchemy on any UPDATE it emits, a
    hand-written UPDATE has to set the column itself.
    """

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


def create_database_engine(database_url: str) -> AsyncEngine:
    """Build the connection pool. Cheap and synchronous, it connects on first use."""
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
    all of its writes land together, or it fails and none of them do, so a
    half-applied request is not a state the database can end up in.

    Depend on it with `session: Annotated[AsyncSession, Depends(db_session)]`.

    **What `after_commit` collected runs once the commit has landed**, and not
    at all on a rollback.
    """
    session_factory: async_sessionmaker[AsyncSession] = request.app.state.db_session_factory
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        await session.commit()
    await after_commit(request)()


def after_commit(request: Request) -> BackgroundTasks:
    """Work to run once this request's session has committed, never before it,
    and never if it rolled back.

    **Not the response's background tasks.** FastAPI runs those *before* a
    dependency's code after `yield`, so they run before `db_session` commits:
    a message published from one reached a worker that could not yet see the
    row it was about, found nothing to do, and was acknowledged, leaving CVs
    at UPLOADED and jobs at PENDING for good. Work handed here runs after the
    commit, which is the only moment a separate process can see what the
    request wrote.
    """
    if not hasattr(request.state, "after_commit"):
        request.state.after_commit = BackgroundTasks()
    tasks: BackgroundTasks = request.state.after_commit
    return tasks


async def session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    """The factory itself, for the few writes that must outlive a failed request.

    `db_session` above rolls back when the request raises, which is right for
    everything a request was trying to do, and wrong for the record *that it
    failed*. A failed sign-in is recorded while the login is being refused, so
    writing it through the request's own session would undo it along with the
    refusal.

    Opening a second session costs a second connection for the moment it is
    held, so this is for facts about the failure, never for ordinary work.
    """
    factory: async_sessionmaker[AsyncSession] = request.app.state.db_session_factory
    return factory


def database_readiness_check(engine: AsyncEngine) -> ReadinessCheck:
    """A check for `/health/ready`: can this instance reach the database at all?

    Deliberately not part of `/health/live`, a database blip must not restart
    every instance at once.
    """

    async def check_database() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    return check_database
