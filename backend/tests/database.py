"""A real PostgreSQL for the tests that need one, and the two-HR fixture.

Everything else in this suite fakes the session, which is enough to show what
statement gets built. Ownership is the one thing that has to be proved against
the database itself: the question is not what the query says, it is what
PostgreSQL hands back when one HR asks for another's row.

These run against `hr_mitra_test` on the compose stack — never the dev
database, which someone is using by hand — and everything they write is rolled
back, so each test starts from an empty database and no two of them can
interfere.

Reusing this for another resource is `async with two_hrs() as (mine, theirs):`
and then whatever rows that resource needs, created through the two scopes.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import pytest
from alembic.config import Config
from sqlalchemy import make_url, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from alembic import command
from app.core.ownership import Scope
from app.features.hr_users import repository as hr_users

# The compose stack publishes PostgreSQL on 15432, with the local-only
# credentials from `.env.example`. A database of its own, not the dev one: a
# test must not be able to touch data someone is looking at, and a rollback is
# not a good enough promise to bet that on.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://hr_mitra:local-dev-only@127.0.0.1:15432/hr_mitra_test",
)

ALEMBIC_DIRECTORY = Path(__file__).resolve().parent.parent / "alembic"

_prepared = False


def prepare_test_database() -> None:
    """Create the database if it is missing, bring it to head, once per session.

    **Skips** rather than fails when PostgreSQL is not there: `make up` is not a
    prerequisite of `make test` for the rest of the suite, and a developer
    running one unrelated test should not need the stack. CI has to run with the
    stack up, so that the skip is never how this suite passes (T27).
    """
    global _prepared
    if _prepared:
        return

    try:
        asyncio.run(_create_database_if_missing())
    except (OSError, SQLAlchemyError) as exc:
        url = make_url(TEST_DATABASE_URL).render_as_string(hide_password=True)
        pytest.skip(f"no PostgreSQL for {url} — run `make up` first ({exc})")

    _migrate()
    _prepared = True


async def _create_database_if_missing() -> None:
    url = make_url(TEST_DATABASE_URL)
    # `CREATE DATABASE` cannot run inside a transaction, hence AUTOCOMMIT, and
    # it has to be issued from some other database on the same server.
    engine = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            exists = await connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
            )
            if not exists:
                # An identifier cannot be a bind parameter. The value is ours,
                # out of TEST_DATABASE_URL, not anything a test supplies.
                await connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        await engine.dispose()


def _migrate() -> None:
    """The real migrations rather than `create_all()`: what these tests run
    against should be the schema that gets deployed, constraints and all.

    Configured in code rather than from `alembic.ini`, because `env.py` calls
    `fileConfig()` on the ini and that would reconfigure logging for the rest of
    the suite. `alembic/env.py` reads `DATABASE_URL` through `Settings`, so it
    is set for the call and put back — every other test needs the URL that
    nothing dials.
    """
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIRECTORY))

    previous = os.environ["DATABASE_URL"]
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    try:
        command.upgrade(config, "head")
    finally:
        os.environ["DATABASE_URL"] = previous


@asynccontextmanager
async def transaction() -> AsyncIterator[AsyncSession]:
    """A session on a transaction that is always rolled back.

    Nothing a test writes survives it, so the database stays empty, the tests
    do not have to agree on an order, and a fixed email address cannot collide
    with the next test's.
    """
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        async with engine.connect() as connection:
            began = await connection.begin()
            db = AsyncSession(bind=connection, expire_on_commit=False)
            try:
                yield db
            finally:
                await db.close()
                # Always a rollback, never a commit: the point of the fixture.
                await began.rollback()
    finally:
        await engine.dispose()


@asynccontextmanager
async def two_hrs() -> AsyncIterator[tuple[Scope, Scope]]:
    """Two HRs who have never heard of each other, as `(mine, theirs)`."""
    async with transaction() as db:
        yield (
            Scope(db, await register_hr(db, "mine@northwind.test")),
            Scope(db, await register_hr(db, "theirs@bluepeak.test")),
        )


async def register_hr(db: AsyncSession, email: str) -> UUID:
    """An HR to hang rows off, for a test that needs the session itself rather
    than a scope — the sessions feature, which runs before a caller exists."""
    hr_user = await hr_users.insert(db, name="Demo HR", email=email, company_name="Demo Company")
    return hr_user.id
