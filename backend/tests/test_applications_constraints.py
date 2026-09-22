"""What the `applications` table itself refuses, regardless of who is asking.

There is no API in front of it yet — T14 uploads the CVs — so these are the
rules the database holds for every writer: the upload endpoint, the worker, a
fix-up script. They have a test of their own because **autogenerate has
silently left a CHECK constraint out of a migration before** (T08.1b), and
nothing else would notice.
"""

import asyncio
from uuid import UUID

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.ownership import Scope
from app.features.applications.model import Application, ApplicationStatus
from app.features.hr_users.model import HrUser
from app.features.jobs import repository as jobs
from app.features.jobs.model import Job, JobStatus
from tests.database import prepare_test_database, register_hr, transaction, two_hrs


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_the_same_cv_cannot_be_uploaded_to_one_opening_twice() -> None:
    """What T14 detects a duplicate with, and the reason it is a constraint
    rather than a check-then-insert: two uploads of one batch race."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            job_id = await _an_opening(mine)
            await _an_upload(mine, job_id, content_hash="the-same-bytes")

            with pytest.raises(IntegrityError, match="uq_applications_job_id_cv_content_hash"):
                await _an_upload(mine, job_id, content_hash="the-same-bytes")

    asyncio.run(check())


def test_the_same_cv_may_be_uploaded_to_a_second_opening() -> None:
    """One candidate applying for two roles is two applications, each with its
    own screening — which is why the constraint is scoped to the job."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            backend = await _an_opening(mine, title="Senior Backend Engineer")
            platform = await _an_opening(mine, title="Platform Engineer")

            await _an_upload(mine, backend, content_hash="the-same-bytes")
            second = await _an_upload(mine, platform, content_hash="the-same-bytes")

            assert second.job_id == platform

    asyncio.run(check())


def test_a_status_outside_the_set_is_refused() -> None:
    """The status drives what the worker picks up and what the HR is shown, so
    a typo must not be storable."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            job_id = await _an_opening(mine)

            with pytest.raises(IntegrityError, match="ck_applications_status_set"):
                await _an_upload(mine, job_id, status="SCREENING")

    asyncio.run(check())


def test_an_upload_knows_nothing_about_the_candidate_yet() -> None:
    """The row is written before the CV has been read, so every candidate
    column is nullable and starts empty — null means not extracted yet, and
    T16 is what fills them in."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            job_id = await _an_opening(mine)

            application = await _an_upload(mine, job_id)

            assert application.status == ApplicationStatus.UPLOADED
            assert application.candidate_name is None
            assert application.candidate_email is None
            assert application.cv_parsed_data is None
            assert application.failure_reason is None

    asyncio.run(check())


def test_an_opening_holding_cvs_cannot_be_deleted() -> None:
    """`job_id` is RESTRICT, not CASCADE. Deleting an opening would otherwise
    destroy every CV sent to it from one statement, with no warning — so the
    database refuses instead, and whoever wants the opening gone has to say
    what should happen to the candidates."""

    async def check() -> None:
        # The session itself: `Scope` has no delete, because nothing in the
        # product deletes a job — status runs forwards only.
        async with transaction() as db:
            mine = Scope(db, await register_hr(db, "mine@northwind.test"))
            job_id = await _an_opening(mine)
            await _an_upload(mine, job_id)

            job = await db.get(Job, job_id)
            assert job is not None
            await db.delete(job)

            with pytest.raises(IntegrityError, match="fk_applications_job_id_jobs"):
                await db.flush()

    asyncio.run(check())


def test_closing_the_account_still_removes_its_applications() -> None:
    """The other half of that choice: RESTRICT on the opening must not make an
    account undeletable. Deleting the HR cascades to their applications and
    their jobs, and the two orders do not fight — which is worth a test,
    because it is the part of RESTRICT that could have gone wrong."""

    async def check() -> None:
        async with transaction() as db:
            hr_user_id = await register_hr(db, "mine@northwind.test")
            mine = Scope(db, hr_user_id)
            await _an_upload(mine, await _an_opening(mine))

            hr_user = await db.get(HrUser, hr_user_id)
            assert hr_user is not None
            await db.delete(hr_user)
            await db.flush()

            assert await mine.all(Application) == []

    asyncio.run(check())


async def _an_opening(scope: Scope, *, title: str = "Senior Backend Engineer") -> UUID:
    job = await jobs.insert(
        scope, title=title, description="Python and PostgreSQL.", status=JobStatus.OPEN
    )
    return job.id


async def _an_upload(
    scope: Scope,
    job_id: UUID,
    *,
    content_hash: str = "e3b0c44298fc1c14",
    status: str = ApplicationStatus.UPLOADED,
) -> Application:
    """What T14 will write: the file, and nothing about the candidate.

    Built through `Scope` rather than a repository because `applications` has
    no reader yet — the repository arrives with the endpoint that needs it.
    """
    return await scope.insert(
        Application(
            job_id=job_id,
            status=status,
            cv_file_name="priya-sharma.pdf",
            cv_storage_uri="cvs/01924f8e-priya-sharma.pdf",
            cv_content_hash=content_hash,
        )
    )
