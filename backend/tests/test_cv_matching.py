"""A CV uploaded without an opening, matched to one on the worker (T35.1).

What is worth protecting is **which opening a CV ends up in, and what happens
when it fits none** — those decide what the HR sees and are the whole of the
feature. The steps run as the task runs them, with the fake model reading the
candidate, so the match is made from what a real run would have on the row.

The score itself is `cv_screenings.fit`, tested here directly because the
weights are the rule a surprising match would be traced back to.
"""

import asyncio
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.core.llm import FakeLlmClient
from app.core.ownership import Scope
from app.core.storage import InMemoryObjectStore
from app.features.applications import repository as applications
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.service import (
    CV_FOLDER,
    NO_MATCH_REASON,
    extract_cv_text,
    match_opening,
    parse_candidate,
    screen_cv,
)
from app.features.cv_screenings import service as cv_screenings
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.jobs import repository as jobs
from app.features.jobs.model import Job, JobStatus
from tests.cv_worker import worker_session
from tests.database import prepare_test_database
from tests.test_screening_pipeline import a_candidate, a_cv, requirement


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def an_opening(
    scope: Scope,
    requirements: list[dict[str, Any]],
    *,
    title: str | None = None,
    status: JobStatus = JobStatus.OPEN,
) -> Job:
    job = await jobs.insert(
        scope,
        title=title or f"Opening {uuid4()}",
        description="What the role needs.",
        status=status,
    )
    job.requirements = requirements
    return job


async def a_cv_without_an_opening(
    scope: Scope, store: InMemoryObjectStore, content_hash: str | None = None
) -> Application:
    name = await store.put(folder=CV_FOLDER, data=a_cv(), content_type="application/pdf")
    return await applications.insert(
        scope,
        job_id=None,
        cv_file_name="priya.pdf",
        cv_storage_uri=name,
        cv_content_hash=content_hash or uuid4().hex,
    )


async def run_the_steps(db: Any, scope: Scope, store: Any, llm: Any, app_id: UUID) -> None:
    """What `screen_application_task` does, minus the sessions."""
    await extract_cv_text(db, scope, store, app_id)
    await parse_candidate(db, scope, llm, app_id)
    await match_opening(db, scope, app_id)
    await screen_cv(db, scope, llm, app_id)


def a_reader() -> FakeLlmClient:
    """The fake model, reading Priya: Python, FastAPI and PostgreSQL, Pune."""
    llm = FakeLlmClient()
    llm.script(a_candidate())
    return llm


def test_a_cv_goes_to_the_opening_it_fits_best_and_is_screened_there() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            backend = await an_opening(
                mine, [requirement("Python"), requirement("FastAPI"), requirement("PostgreSQL")]
            )
            # Newer, so it would win a tie — and fits worse, so it must not.
            await an_opening(mine, [requirement("Python"), requirement("Kubernetes")])
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, a_reader(), application.id)

            assert application.job_id == backend.id
            assert application.status == ApplicationStatus.SCREENED
            # Screened against the winner, exactly as an upload there would be.
            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == ScreeningDecision.PASS

    asyncio.run(check())


def test_of_two_openings_it_fits_equally_the_newer_one_wins() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            await an_opening(mine, [requirement("Python")])
            # A job id orders by the millisecond and is random within one, so
            # "newer" needs a millisecond to mean something.
            await asyncio.sleep(0.002)
            newer = await an_opening(mine, [requirement("Python")])
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, a_reader(), application.id)

            assert application.job_id == newer.id

    asyncio.run(check())


def test_a_draft_is_matched_to_because_every_opening_is_one() -> None:
    """Nothing in the product publishes an opening yet, so a rule that skipped
    drafts would match nothing at all."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            draft = await an_opening(mine, [requirement("Python")], status=JobStatus.DRAFT)
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, a_reader(), application.id)

            assert application.job_id == draft.id

    asyncio.run(check())


def test_a_closed_opening_is_not_matched_to() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            await an_opening(mine, [requirement("Python")], status=JobStatus.CLOSED)
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, a_reader(), application.id)

            assert application.job_id is None

    asyncio.run(check())


def test_an_archived_opening_is_not_matched_to() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            archived = await an_opening(mine, [requirement("Python")])
            archived.archived_at = archived.created_at
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, a_reader(), application.id)

            assert application.job_id is None

    asyncio.run(check())


def test_another_hrs_opening_is_never_a_match() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, theirs):
            await an_opening(theirs, [requirement("Python"), requirement("FastAPI")])
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, a_reader(), application.id)

            assert application.job_id is None

    asyncio.run(check())


def test_a_cv_that_fits_nothing_is_kept_and_rejected_with_the_reason() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            await an_opening(mine, [requirement("Kubernetes"), requirement("Go")])
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, a_reader(), application.id)

            assert application.job_id is None
            assert application.status == ApplicationStatus.SCREENED
            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == ScreeningDecision.REJECT
            assert screening.reason == NO_MATCH_REASON

    asyncio.run(check())


def test_a_cv_nothing_could_be_read_from_is_reviewed_not_rejected() -> None:
    """The model failing to read the candidate is thin evidence, and the
    product does not reject on thin evidence (T17)."""
    store = InMemoryObjectStore()
    silent = FakeLlmClient()  # scripted with nothing, so reading the candidate fails

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            await an_opening(mine, [requirement("Python")])
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, silent, application.id)

            assert application.job_id is None
            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == ScreeningDecision.REVIEW

    asyncio.run(check())


def test_a_cv_the_winning_opening_already_holds_is_reported_by_name() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            job = await an_opening(mine, [requirement("Python")], title="Data Engineer")
            name = await store.put(folder=CV_FOLDER, data=a_cv(), content_type="application/pdf")
            await applications.insert(
                mine,
                job_id=job.id,
                cv_file_name="priya.pdf",
                cv_storage_uri=name,
                cv_content_hash="same-bytes",
            )
            application = await a_cv_without_an_opening(mine, store, content_hash="same-bytes")

            await run_the_steps(db, mine, store, a_reader(), application.id)

            assert application.job_id is None
            assert application.status == ApplicationStatus.FAILED
            assert application.failure_reason == "This CV is already in Data Engineer."

    asyncio.run(check())


def test_a_cv_uploaded_to_an_opening_stays_there() -> None:
    """Every upload on an opening's own page goes through this step too, and
    must come out of it exactly where it went in."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            chosen = await an_opening(mine, [requirement("Kubernetes")])
            await an_opening(mine, [requirement("Python"), requirement("FastAPI")])
            name = await store.put(folder=CV_FOLDER, data=a_cv(), content_type="application/pdf")
            application = await applications.insert(
                mine,
                job_id=chosen.id,
                cv_file_name="priya.pdf",
                cv_storage_uri=name,
                cv_content_hash=uuid4().hex,
            )

            await run_the_steps(db, mine, store, a_reader(), application.id)

            assert application.job_id == chosen.id

    asyncio.run(check())


def test_a_required_match_counts_double_a_preferred_one() -> None:
    parsed = {
        "skills": [
            {"value": "Python", "evidence": "Python services"},
            {"value": "FastAPI", "evidence": "rewrote it in FastAPI"},
        ]
    }

    assert cv_screenings.fit([requirement("Python")], parsed) == 2
    assert cv_screenings.fit([requirement("Python", necessity="PREFERRED")], parsed) == 1
    assert (
        cv_screenings.fit(
            [requirement("Python"), requirement("FastAPI", necessity="PREFERRED")], parsed
        )
        == 3
    )
    # Not claimed on the CV: nothing, rather than a guess.
    assert cv_screenings.fit([requirement("Kubernetes")], parsed) == 0
    assert cv_screenings.fit([requirement("Python")], None) == 0
