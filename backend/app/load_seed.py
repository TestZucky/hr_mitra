"""Load-test accounts: `python -m app.load_seed 50`.

Creates that many confirmed HR accounts, `load-001@loadtest.test` and on, all
with the dev seed's password, so the k6 scripts in `tools/load_test` can sign
in without an inbox. Idempotent, like the dev seed.

Refuses to run outside dev, and the load-test VM runs as dev for that reason
(`compose.loadtest.yaml`). Nothing here can reach a real inbox: `.test` is a
reserved domain.
"""

import argparse
import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import ConfigurationError, load_settings, require_dev
from app.core.db import create_database_engine, create_session_factory
from app.core.logs import configure_logging
from app.features.hr_users import repository as hr_users
from app.features.hr_users.passwords import hash_password
from app.seed import DEMO_PASSWORD

logger = logging.getLogger(__name__)

MAX_ACCOUNTS = 500


def email_of(number: int) -> str:
    return f"load-{number:03d}@loadtest.test"


async def seed(session: AsyncSession, count: int) -> int:
    """Create the accounts that are missing and return how many that was."""
    # One hash for all of them: Argon2 is slow on purpose, and the same
    # password hashed once is the same password.
    password_hash = hash_password(DEMO_PASSWORD)
    created = 0
    for number in range(1, count + 1):
        email = email_of(number)
        if await hr_users.get_by_email(session, email) is not None:
            continue
        hr_user = await hr_users.insert(
            session,
            name=f"Load Test {number:03d}",
            email=email,
            company_name="Load Test",
            password_hash=password_hash,
        )
        hr_user.email_verified_at = datetime.now(UTC)
        created += 1
    await session.flush()
    return created


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("count", type=int, help=f"how many accounts, at most {MAX_ACCOUNTS}")
    args = parser.parse_args()
    if not 1 <= args.count <= MAX_ACCOUNTS:
        raise SystemExit(f"count must be between 1 and {MAX_ACCOUNTS}")

    try:
        settings = load_settings()
        require_dev(settings, "the load-test seed")
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from None
    configure_logging(settings.log_level)

    async def run() -> int:
        engine = create_database_engine(str(settings.database_url))
        try:
            async with create_session_factory(engine)() as session:
                created = await seed(session, args.count)
                await session.commit()
                return created
        finally:
            await engine.dispose()

    created = asyncio.run(run())
    logger.info(
        "load-test accounts seeded",
        extra={"event": "load_seed.done", "accounts": created, "wanted": args.count},
    )


if __name__ == "__main__":
    main()
