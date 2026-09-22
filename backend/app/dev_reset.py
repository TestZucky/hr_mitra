"""Rebuild dev from nothing: `python -m app.dev_reset`, or `make dev-reset`
from the repo root.

Drops and migrates — **one command, guarded once, at the start**. The obvious
alternative, chaining the steps in the Makefile, would drop the schema before
anything had checked which database it was talking to.

**It leaves the database empty.** No demo HR, no demo openings, nothing. What
comes back is the schema and not one row, so the first thing anybody does
afterwards is sign up through the product — which is the only way to know the
product works. Seed data is a convenience that quietly becomes the thing you
test against: a job nobody created through the API, an account nobody signed up
for. `make seed` is still there and still idempotent for when that convenience
is wanted; it is no longer what "reset" means.

Dropping the schema rather than downgrading to base is deliberate: it removes
whatever a half-finished branch left behind as well, so what comes back is
exactly what the migrations say it should be.

**Redis and the bucket go too.** "Rebuild from nothing" is not true of a command
that leaves a rate-limit counter blocking signups against a database that no
longer has the account, or a bucket of job descriptions whose rows are gone. The
first of those cost a debugging session; the second is a slow leak nobody would
notice.
"""

import asyncio
import logging
from pathlib import Path

from alembic.config import Config
from google.api_core.exceptions import GoogleAPIError
from google.auth.credentials import AnonymousCredentials
from google.cloud.storage import Client
from sqlalchemy import text

from alembic import command
from app.core.config import ConfigurationError, Settings, load_settings, require_dev
from app.core.db import create_database_engine
from app.core.logs import configure_logging
from app.core.redis import create_redis_client
from app.core.storage import EMULATOR_PROJECT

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


async def empty_redis(settings: Settings) -> None:
    """Rate-limit counters and lockouts. Nothing here is a record — it is all
    state that only makes sense against the rows being dropped."""
    client = create_redis_client(str(settings.redis_url))
    try:
        await client.flushdb()
    finally:
        await client.aclose()


def empty_bucket(settings: Settings) -> int:
    """Every object in this environment's bucket; returns how many went.

    Talks to the SDK directly rather than through `ObjectStore`, which has no
    delete and does not need one until T30 — widening a seam the application
    uses, for a dev-only script, would be the wrong trade.

    Missing bucket or unreachable emulator is not an error: `make up` may simply
    not be running, and the database half of this is still worth doing.
    """
    client = Client(
        project=EMULATOR_PROJECT if settings.storage_api_endpoint else None,
        credentials=AnonymousCredentials() if settings.storage_api_endpoint else None,
        client_options=(
            {"api_endpoint": settings.storage_api_endpoint}
            if settings.storage_api_endpoint
            else None
        ),
    )
    try:
        bucket = client.bucket(settings.storage_bucket)
        removed = 0
        for blob in bucket.list_blobs():
            blob.delete()
            removed += 1
        return removed
    except (OSError, GoogleAPIError) as exc:
        logger.warning(
            "bucket not emptied", extra={"event": "dev_reset.bucket_skipped", "reason": str(exc)}
        )
        return 0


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

    asyncio.run(empty_redis(settings))
    removed = empty_bucket(settings)

    logger.info(
        "dev reset finished — the database is empty, sign up to start",
        extra={"event": "dev_reset.finished", "objectsRemoved": removed},
    )


if __name__ == "__main__":
    main()
