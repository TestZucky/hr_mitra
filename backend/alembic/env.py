"""Alembic environment.

The database URL comes from the app's own settings, not from `alembic.ini`, so
there is one source of truth for it and no connection string is committed.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from app import features  # noqa: F401  (registers every table on Base.metadata)
from app.core.config import load_settings
from app.core.db import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Autogenerate diffs the models against the database, so every model module has
# to have been imported by the time this runs — hence the import above.
target_metadata = Base.metadata

database_url = str(load_settings().database_url)


def run_migrations_offline() -> None:
    """Print the SQL instead of running it (`alembic upgrade head --sql`).

    Worth using before a migration touches production: it is the DDL, reviewable
    before anything is applied.
    """
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        # Off by default, so a changed column type would otherwise be missed by
        # autogenerate and silently left as it is.
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    # NullPool: this process runs one migration and exits, so pooling would only
    # leave a connection open at the end.
    connectable = create_async_engine(database_url, poolclass=pool.NullPool)

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
