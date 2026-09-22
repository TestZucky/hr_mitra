"""Ownership isolation extended to applications and their screenings (T10).

The pattern `test_jobs_isolation.py` set, on the tables that hold the most
sensitive data in the product: a CV, what was parsed out of it, and what the
engine concluded about the person. One HR must not be able to reach another
HR's candidates by guessing an id, by listing, or by asking for a screening.

There is no repository for either table yet — T14 uploads the CVs and T17
writes the decisions — so these go through `Scope` directly, which is the layer
the guarantee actually lives at.
"""

import asyncio
from uuid import UUID

import pytest

from app.core.ownership import Scope
from app.features.applications.model import Application
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.jobs import repository as jobs
from app.features.jobs.model import JobStatus
from tests.database import prepare_test_database, two_hrs


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_another_hrs_application_cannot_be_read_by_its_id() -> None:
    """The plain attack, on the table holding the CV: ids travel in URLs, so
    guessing one must get nowhere."""

    async def check() -> None:
        async with two_hrs() as (mine, theirs):
            application = await _an_upload(theirs)

            assert await _application(mine, application.id) is None
            # Present, just not mine — otherwise this passes for the wrong reason.
            assert await _application(theirs, application.id) is not None

    asyncio.run(check())


def test_a_list_holds_only_the_callers_own_applications() -> None:
    """Where a forgotten owner filter shows up as another customer's candidates
    on the screen, rather than as a 404 nobody sees."""

    async def check() -> None:
        async with two_hrs() as (mine, theirs):
            await _an_upload(mine, file_name="priya-sharma.pdf")
            await _an_upload(theirs, file_name="rahul-nair.pdf")

            assert [row.cv_file_name for row in await mine.all(Application)] == ["priya-sharma.pdf"]
            assert [row.cv_file_name for row in await theirs.all(Application)] == ["rahul-nair.pdf"]

    asyncio.run(check())


def test_another_hrs_screening_cannot_be_read_even_with_its_application_id() -> None:
    """A screening quotes the CV as its evidence, so reaching one is reaching
    the candidate's own words. Knowing the application's id is not enough."""

    async def check() -> None:
        async with two_hrs() as (mine, theirs):
            application = await _an_upload(theirs)
            await _a_screening(theirs, application.id)

            assert await mine.all(CvScreening, CvScreening.application_id == application.id) == []
            assert len(await theirs.all(CvScreening)) == 1

    asyncio.run(check())


def test_a_row_carrying_another_owner_is_still_written_to_the_caller() -> None:
    """The write side of the rule: a row built with someone else's
    `hr_user_id` is stored as the caller's, so no request body and no worker
    payload can plant a candidate in another account."""

    async def check() -> None:
        async with two_hrs() as (mine, theirs):
            job = await jobs.insert(
                mine, title="Data Analyst", description="SQL.", status=JobStatus.OPEN
            )
            planted = await mine.insert(
                Application(
                    hr_user_id=theirs.hr_user_id,
                    job_id=job.id,
                    cv_file_name="planted.pdf",
                    cv_storage_uri="cvs/planted.pdf",
                    cv_content_hash="planted",
                )
            )

            assert await _application(theirs, planted.id) is None
            assert await theirs.all(Application) == []
            assert await _application(mine, planted.id) is not None

    asyncio.run(check())


async def _application(scope: Scope, application_id: UUID) -> Application | None:
    return await scope.first(Application, Application.id == application_id)


async def _an_upload(scope: Scope, *, file_name: str = "priya-sharma.pdf") -> Application:
    """An opening of this HR's, and one CV uploaded against it."""
    job = await jobs.insert(
        scope, title="Senior Backend Engineer", description="Python.", status=JobStatus.OPEN
    )
    return await scope.insert(
        Application(
            job_id=job.id,
            cv_file_name=file_name,
            cv_storage_uri=f"cvs/{file_name}",
            cv_content_hash=file_name,
        )
    )


async def _a_screening(
    scope: Scope,
    application_id: UUID,
    *,
    decision: str = ScreeningDecision.PASS,
) -> CvScreening:
    return await scope.insert(
        CvScreening(
            application_id=application_id,
            decision=decision,
            reason="Meets every required skill, with five years of Python.",
            model_name="claude-sonnet-5",
            prompt_version="v1",
        )
    )
