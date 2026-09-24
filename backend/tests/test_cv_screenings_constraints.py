"""What the `cv_screenings` table itself refuses, and what it keeps.

There is no engine in front of it yet — T17 writes the decisions — so these are
the rules the database holds for every writer. The append-only one has no
constraint enforcing it, the same way `audit_logs` has none: what these tests
show is that inserting twice is a history rather than an overwrite, which is
what a retry (T17.4) depends on.
"""

import asyncio
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.ownership import Scope
from app.features.applications.model import Application
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.jobs import repository as jobs
from app.features.jobs.model import JobStatus
from tests.database import prepare_test_database, register_hr, transaction, two_hrs


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_a_decision_outside_the_set_is_refused() -> None:
    """The decision is what the HR acts on and what T18 measures, so a typo
    must not be storable."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            application = await _an_upload(mine)

            with pytest.raises(IntegrityError, match="ck_cv_screenings_decision_set"):
                await _a_screening(mine, application.id, decision="MAYBE")

    asyncio.run(check())


def test_a_match_percent_outside_nought_to_a_hundred_is_refused() -> None:
    """The bar (T39.2) compares against it, so a 120 would clear every bar and
    a -5 none. Refused for every writer, not only the policy (D17)."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            application = await _an_upload(mine)

            with pytest.raises(IntegrityError, match="ck_cv_screenings_match_percent_range"):
                await _a_screening(mine, application.id, match_percent=101)

    asyncio.run(check())


def test_a_retry_keeps_the_previous_decision_rather_than_replacing_it() -> None:
    """Append-only, which is the whole reason there is no `updated_at` here:
    what the engine used to think about a candidate survives a re-run, and
    T17.4 retries by inserting rather than by updating."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            application = await _an_upload(mine)

            first = await _a_screening(mine, application.id, decision=ScreeningDecision.REVIEW)
            second = await _a_screening(mine, application.id, decision=ScreeningDecision.PASS)

            history = await mine.all(CvScreening)
            assert {row.id for row in history} == {first.id, second.id}
            assert first.decision == ScreeningDecision.REVIEW

    asyncio.run(check())


def test_two_screenings_written_together_share_a_created_at() -> None:
    """`now()` is the *transaction's* start time, so "the latest `created_at`
    wins" only orders screenings that were written in separate transactions —
    which is what the product does, a screening per task and a retry per
    request. This is here so the limit is a known one rather than a surprise
    for whoever writes the read in T19."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            application = await _an_upload(mine)

            first = await _a_screening(mine, application.id)
            second = await _a_screening(mine, application.id)

            assert first.created_at == second.created_at

    asyncio.run(check())


def test_a_screening_of_an_application_that_is_not_there_is_refused() -> None:
    """A decision about nothing is not a row worth keeping, however it was
    asked for — a stale task on the queue, or a retry of a deleted candidate."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            with pytest.raises(IntegrityError, match="fk_cv_screenings_application_id"):
                await _a_screening(mine, uuid4())

    asyncio.run(check())


def test_deleting_the_application_takes_its_screenings_with_it() -> None:
    """How erasure works (T30): the candidate is deleted by their application,
    and the evidence quoted about them goes in the same statement rather than
    being left behind for someone to find."""

    async def check() -> None:
        # The session itself, not just a scope: erasure is the one thing here
        # that deletes, and `Scope` has no delete because nothing in the
        # product does yet.
        async with transaction() as db:
            mine = Scope(db, await register_hr(db, "mine@northwind.test"))
            application = await _an_upload(mine)
            await _a_screening(mine, application.id)

            await db.delete(application)
            await db.flush()

            assert await mine.all(CvScreening) == []

    asyncio.run(check())


def test_a_screening_may_say_no_model_was_called() -> None:
    """The rule layer (T17.1) can settle a CV on its own, and naming a model
    there would claim something that never ran."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            application = await _an_upload(mine)

            screening = await mine.insert(
                CvScreening(
                    application_id=application.id,
                    decision=ScreeningDecision.REJECT,
                    reason="Needs 4 years; the CV shows 2.1.",
                )
            )

            assert screening.model_name is None
            assert screening.matched_requirements == []
            assert screening.uncertain_requirements == []

    asyncio.run(check())


async def _an_upload(scope: Scope) -> Application:
    """An opening of this HR's, and one CV uploaded against it."""
    job = await jobs.insert(
        scope, title="Senior Backend Engineer", description="Python.", status=JobStatus.OPEN
    )
    return await scope.insert(
        Application(
            job_id=job.id,
            cv_file_name="priya-sharma.pdf",
            cv_storage_uri="cvs/priya-sharma.pdf",
            cv_content_hash="e3b0c44298fc1c14",
        )
    )


async def _a_screening(
    scope: Scope,
    application_id: UUID,
    *,
    decision: str = ScreeningDecision.PASS,
    match_percent: int | None = None,
) -> CvScreening:
    return await scope.insert(
        CvScreening(
            application_id=application_id,
            decision=decision,
            match_percent=match_percent,
            reason="Meets every required skill, with five years of Python.",
            model_name="claude-sonnet-5",
            prompt_version="v1",
        )
    )
