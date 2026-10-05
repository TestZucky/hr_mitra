"""What the `jobs` table itself refuses, regardless of who is asking.

The API checks the pay band too (T08.1b). This is the check that holds for
every other writer, a fix-up script, an importer, a hand-typed UPDATE, and
the reason it has a test of its own is that **autogenerate left the constraint
out of the migration**, silently, and nothing else would have noticed.
"""

import asyncio

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.pay import SalaryPeriod
from app.features.jobs import repository as jobs
from app.features.jobs.model import JobStatus
from tests.database import prepare_test_database, two_hrs


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_a_pay_band_that_runs_backwards_is_refused() -> None:
    async def check() -> None:
        async with two_hrs() as (mine, _):
            with pytest.raises(IntegrityError, match="ck_jobs_salary_band_range"):
                await jobs.insert(
                    mine,
                    title="Backwards",
                    description="Pays less at the top.",
                    status=JobStatus.DRAFT,
                    salary_min=3_000_000,
                    salary_max=2_000_000,
                    salary_period=SalaryPeriod.YEAR,
                )

    asyncio.run(check())


def test_a_strictness_bar_outside_nought_to_a_hundred_is_refused() -> None:
    """T39.2. A bar of 120 would hide every candidate and one of -5 none, for
    any writer, the API validates it too, but this is the one place that
    holds for all of them."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            with pytest.raises(IntegrityError, match="ck_jobs_min_match_percent_range"):
                await jobs.insert(
                    mine,
                    title="Too strict",
                    description="Nobody could meet it.",
                    status=JobStatus.DRAFT,
                    min_match_percent=120,
                )

    asyncio.run(check())


def test_a_band_open_at_one_end_is_allowed() -> None:
    """`NULL` on either side makes the check unknown rather than false, which
    is what lets an HR post "from 20 LPA" without naming a ceiling."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            job = await jobs.insert(
                mine,
                title="Open ended",
                description="From twenty upwards.",
                status=JobStatus.DRAFT,
                salary_min=2_000_000,
                salary_period=SalaryPeriod.YEAR,
            )

            assert job.salary_max is None

    asyncio.run(check())


def test_a_job_created_without_any_of_them_is_still_valid() -> None:
    """Every one of these columns is nullable on purpose: the jobs that existed
    before them have no answer, and the seed is not the only writer."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            job = await jobs.insert(
                mine, title="Bare", description="Title and text only.", status=JobStatus.DRAFT
            )

            assert job.department is None
            assert job.salary_min is None

    asyncio.run(check())
