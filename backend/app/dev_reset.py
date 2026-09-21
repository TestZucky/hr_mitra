"""Rebuild the dev database from nothing: `python -m app.dev_reset`, or
`make dev-reset` from the repo root.

Drops, migrates and seeds — **one command, guarded once, at the start**. The
obvious alternative, chaining the three steps in the Makefile, would drop the
schema before anything had checked which database it was talking to.

Dropping the schema rather than downgrading to base is deliberate: it removes
whatever a half-finished branch left behind as well, so what comes back is
exactly what the migrations say it should be.
"""

import asyncio
import logging
from pathlib import Path

from alembic.config import Config
from sqlalchemy import text

from alembic import command
from app import seed
from app.core.config import ConfigurationError, Settings, load_settings, require_dev
from app.core.db import create_database_engine
from app.core.logs import configure_logging

logger = logging.getLogger(__name__)

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def _host_of(settings: Settings) -> str | None:
    """`PostgresDsn` is a multi-host URL, so the host is a list entry. Only the
    host: the URL itself carries the password."""
    hosts = settings.database_url.hosts()
    return hosts[0]["host"] if hosts else None


async def drop_schema(settings: Settings) -> None:
    engine = create_database_engine(str(settings.database_url))
    try:
        async with engine.begin() as connection:
            await connection.execute(text("DROP SCHEMA public CASCADE"))
            await connection.execute(text("CREATE SCHEMA public"))
    finally:
        await engine.dispose()


def main() -> None:
    try:
        settings = load_settings()
        require_dev(settings, "dev-reset")
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from None

    configure_logging(settings.log_level)
    # The host, never the URL: the URL carries the password. `APP_ENV=dev` with
    # a `DATABASE_URL` pointing somewhere real is the one mistake this command
    # cannot catch for you, so it says out loud what it is about to empty.
    logger.warning(
        "dropping every table",
        extra={"event": "dev_reset.dropping", "host": _host_of(settings)},
    )
    asyncio.run(drop_schema(settings))

    # Synchronous, and outside any running loop: alembic/env.py starts its own
    # with asyncio.run, which would raise if this were called from inside one.
    command.upgrade(Config(str(ALEMBIC_INI)), "head")

    created = asyncio.run(seed.seed_with(settings))
    logger.info(
        "dev reset finished",
        extra={
            "event": "dev_reset.finished",
            "hrUsersCreated": created.hr_users,
            "jobsCreated": created.jobs,
        },
    )


if __name__ == "__main__":
    main()
