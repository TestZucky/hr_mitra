"""Dev seed data: `python -m app.seed`, or `make seed` from the repo root.

Idempotent, so it can be run against a database that already has some of this
in it. Two HRs rather than one on purpose, ownership isolation (D10, T05) is
the kind of thing you want to be able to see by hand, and you cannot see it
with a single tenant.

Refuses to run outside dev. Everything here is invented; no value is ever
copied from prod, and the addresses use the reserved `.test` domain so none of
them can reach a real inbox.
"""

import asyncio
import logging
from datetime import UTC, datetime
from typing import NamedTuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import ConfigurationError, Settings, load_settings, require_dev
from app.core.countries import INDIA
from app.core.db import create_database_engine, create_session_factory
from app.core.logs import configure_logging
from app.core.ownership import Scope
from app.core.pay import SalaryPeriod
from app.features.hr_users import repository as hr_users
from app.features.hr_users.passwords import hash_password
from app.features.jobs import repository as jobs
from app.features.jobs.model import JobStatus, WorkMode

logger = logging.getLogger(__name__)


class DemoJob(NamedTuple):
    title: str
    description: str
    status: JobStatus
    department: str
    location: str
    work_mode: WorkMode
    # Whole rupees a year.
    salary_min: int
    salary_max: int
    experience: str
    notice_period: str
    # The form's prefill, so seeded openings negotiate like new ones do.
    max_hike_percent: int = 30


class DemoHr(NamedTuple):
    name: str
    email: str
    company_name: str
    jobs: tuple[DemoJob, ...]


# The same password for both demo HRs, so that signing in to dev is one thing
# to remember rather than two. Safe to read: it only ever reaches a database
# `make dev-reset` rebuilds from nothing, and prod holds no demo account.
#
# It satisfies `PASSWORD_RULES`, which this script bypasses by hashing
# directly, a dev password the product would refuse at signup is a developer
# quietly working with a different set of rules than their users.
DEMO_PASSWORD = "Demo-Password-Not-Secret-1"  # noqa: S105

DEMO_HRS = (
    DemoHr(
        name="Asha Menon",
        email="asha@northwind.test",
        company_name="Northwind Analytics",
        jobs=(
            DemoJob(
                "Senior Backend Engineer",
                "Python and PostgreSQL, five years or more. Owns a service end to end.",
                JobStatus.OPEN,
                "Engineering",
                "Pune",
                WorkMode.HYBRID,
                1_800_000,
                2_400_000,
                "5 to 8 years",
                "60 days",
            ),
            DemoJob(
                "Data Analyst",
                "SQL and dashboards. Not advertised yet.",
                JobStatus.DRAFT,
                "Analytics",
                "Remote",
                WorkMode.REMOTE,
                1_200_000,
                1_800_000,
                "2 to 5 years",
                "30 days",
            ),
        ),
    ),
    DemoHr(
        name="Rahul Iyer",
        email="rahul@bluepeak.test",
        company_name="Bluepeak Labs",
        jobs=(
            DemoJob(
                "Frontend Engineer",
                "React and TypeScript. Cares how it feels on a phone.",
                JobStatus.OPEN,
                "Engineering",
                "Bengaluru",
                WorkMode.ONSITE,
                1_500_000,
                2_200_000,
                "3 to 6 years",
                "Immediate",
            ),
            DemoJob(
                "DevOps Engineer",
                "Terraform and GCP. Filled in March.",
                JobStatus.CLOSED,
                "Platform",
                "Hyderabad",
                WorkMode.ONSITE,
                2_000_000,
                3_000_000,
                "4 to 8 years",
                "90 days",
            ),
        ),
    ),
)


class Created(NamedTuple):
    hr_users: int
    jobs: int


async def seed(session: AsyncSession) -> Created:
    """Create anything missing and leave anything already there alone.

    Look-then-insert rather than an upsert, because `jobs` has no unique
    constraint on (owner, title) and does not need one for a dev script's sake.
    Returns what it created, so a second run visibly does nothing.
    """
    hr_users_created = 0
    jobs_created = 0

    for demo in DEMO_HRS:
        hr_user = await hr_users.get_by_email(session, demo.email)
        if hr_user is None:
            hr_user = await hr_users.insert(
                session,
                name=demo.name,
                email=demo.email,
                company_name=demo.company_name,
                # Without a password the demo HRs exist but cannot sign in,
                # which makes dev useless for trying the product.
                password_hash=hash_password(DEMO_PASSWORD),
            )
            # And signing in is refused until the address is confirmed
            # (T06.4c), which no demo account can do, there is no inbox behind
            # `@northwind.test`. Confirmed here, so `make seed` still produces
            # accounts somebody can actually use.
            hr_user.email_verified_at = datetime.now(UTC)
            await session.flush()
            hr_users_created += 1

        # A command has no request to take a caller from, so it says whose data
        # it is writing. Owned rows are reached the same way here as in an
        # endpoint, there is no second, unscoped path for a script to use.
        scope = Scope(session, hr_user.id)
        for job in demo.jobs:
            if await jobs.get_by_title(scope, job.title) is None:
                await jobs.insert(
                    scope,
                    title=job.title,
                    description=job.description,
                    status=job.status,
                    department=job.department,
                    location=job.location,
                    work_mode=job.work_mode,
                    country=INDIA,
                    salary_min=job.salary_min,
                    salary_max=job.salary_max,
                    salary_period=SalaryPeriod.YEAR,
                    experience=job.experience,
                    notice_period=job.notice_period,
                    max_hike_percent=job.max_hike_percent,
                )
                jobs_created += 1

    return Created(hr_users_created, jobs_created)


async def seed_with(settings: Settings) -> Created:
    """Open a connection of its own: this runs as a command, not in a request."""
    engine = create_database_engine(str(settings.database_url))
    try:
        async with create_session_factory(engine)() as session:
            created = await seed(session)
            await session.commit()
            return created
    finally:
        await engine.dispose()


def main() -> None:
    try:
        settings = load_settings()
        require_dev(settings, "the seed")
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from None

    configure_logging(settings.log_level)
    created = asyncio.run(seed_with(settings))
    logger.info(
        "seed finished",
        extra={
            "event": "seed.finished",
            "hrUsersCreated": created.hr_users,
            "jobsCreated": created.jobs,
        },
    )


if __name__ == "__main__":
    main()
