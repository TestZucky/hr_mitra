"""A CV uploaded without an opening, matched to one on the worker (T35.1).

What is worth protecting is **which opening a CV ends up in, and what happens
when it fits none**, those decide what the HR sees and are the whole of the
feature. **The role decides where a CV may go** (2026-10-05): only an opening
the model says is the candidate's line of work can take it, and the
requirements only pick between those. The steps run as the task runs them,
with the fake model answering the one call a CV gets, about the candidate and about every recruiting
opening's requirements at once, so the match is made from what a real run
would have.

The score itself is `cv_screenings.fit`, tested here directly because the
weights are the rule a surprising match would be traced back to.
"""

import asyncio
from collections.abc import Sequence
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
    screen_cv,
)
from app.features.cv_screenings import service as cv_screenings
from app.features.cv_screenings.matching import (
    NO_OPENINGS,
    Match,
    MatchVerdict,
    Opening,
    Resolved,
    RoleFit,
    role_fits,
)
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.jobs import repository as jobs
from app.features.jobs.model import Job, JobStatus
from tests.cv_worker import worker_session
from tests.database import prepare_test_database
from tests.test_screening_pipeline import a_cv, reading, requirement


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
    await screen_cv(db, scope, llm, app_id)


# Every opening a test makes, as far as the role goes: what the tests about
# the requirements read the CV as, so it is the requirements that decide.
EVERY_OPENING = range(10)


def a_reader(*matches: Match, fits: Sequence[int] = EVERY_OPENING) -> FakeLlmClient:
    """The fake model, reading Priya: Python, FastAPI and PostgreSQL, Pune,
    and, about the requirements, whatever `matches` says, and that the
    openings numbered in `fits`, newest first, are her line of work."""
    answer = reading(None, *matches)
    answer.roles = [
        RoleFit(opening=number, fits=True, evidence="Backend Engineer") for number in fits
    ]
    llm = FakeLlmClient()
    llm.script(answer)
    return llm


def test_a_cv_goes_to_the_opening_it_fits_best_and_is_screened_there() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            backend = await an_opening(
                mine, [requirement("Python"), requirement("FastAPI"), requirement("PostgreSQL")]
            )
            # Newer, so it would win a tie, and fits worse, so it must not.
            await an_opening(mine, [requirement("Python"), requirement("Kubernetes")])
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, a_reader(), application.id)

            assert application.job_id == backend.id
            # A PASS against the winner moves on by itself (D23).
            assert application.status == ApplicationStatus.TELEPHONIC_ROUND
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


@pytest.mark.parametrize("status", [JobStatus.DRAFT, JobStatus.HOLD, JobStatus.CLOSED])
def test_only_an_opening_that_is_recruiting_is_matched_to(status: JobStatus) -> None:
    """A draft takes no CVs until it is published, a paused opening is one the
    HR has said not to send more to, and a closed one takes none (T36)."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            await an_opening(mine, [requirement("Python")], status=status)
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


def test_a_cv_whose_line_of_work_no_opening_is_is_kept_and_rejected_with_the_reason() -> None:
    """What every CV has does not place one: Priya meets this opening's
    Python, but it is not her line of work, so it does not get her."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            await an_opening(mine, [requirement("Python")], title="Customer Support Executive")
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, a_reader(fits=[]), application.id)

            assert application.job_id is None
            assert application.status == ApplicationStatus.SCREENED
            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == ScreeningDecision.REJECT
            assert screening.reason == NO_MATCH_REASON

    asyncio.run(check())


def test_the_role_decides_before_the_requirements() -> None:
    """The kitchen helper in a Python Developer opening (2026-10-05). The
    newer opening's requirements are all on the CV and the older one's are
    not, but only the older one is the candidate's line of work."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            cook = await an_opening(mine, [requirement("Kubernetes")], title="Home Cook")
            await asyncio.sleep(0.002)
            await an_opening(mine, [requirement("Python")], title="Python Developer")
            application = await a_cv_without_an_opening(mine, store)

            # Newest first: the Python opening is 0, the cook's 1.
            await run_the_steps(db, mine, store, a_reader(fits=[1]), application.id)

            assert application.job_id == cook.id
            # Placed by its role, and screened there like any other CV.
            assert application.status == ApplicationStatus.SCREENED

    asyncio.run(check())


def test_the_openings_are_numbered_for_the_role_question_only_when_placing() -> None:
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            chosen = await an_opening(mine, [requirement("Python")], title="Data Engineer")
            await asyncio.sleep(0.002)
            await an_opening(mine, [requirement("Python")], title="Home Cook")
            placed = a_reader()
            await run_the_steps(
                db, mine, store, placed, (await a_cv_without_an_opening(mine, store)).id
            )
            name = await store.put(folder=CV_FOLDER, data=a_cv(), content_type="application/pdf")
            sent = await applications.insert(
                mine,
                job_id=chosen.id,
                cv_file_name="priya.pdf",
                cv_storage_uri=name,
                cv_content_hash=uuid4().hex,
            )
            judged = a_reader()
            await run_the_steps(db, mine, store, judged, sent.id)

            assert "0. Home Cook\n1. Data Engineer" in placed.asked[0].prompt
            assert NO_OPENINGS in judged.asked[0].prompt

    asyncio.run(check())


def test_an_opening_is_only_the_line_of_work_with_a_quote() -> None:
    openings = [Opening("Python Developer", []), Opening("Home Cook", [])]

    assert role_fits(
        openings,
        [
            RoleFit(opening=0, fits=True, evidence=" "),
            RoleFit(opening=1, fits=True, evidence="Kitchen Helper, Taj Hotel"),
            # A number past the list is the model's mistake, not an opening.
            RoleFit(opening=7, fits=True, evidence="Cook"),
        ],
    ) == [False, True]
    # An opening the model said nothing about is not a fit.
    assert role_fits(openings, []) == [False, False]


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


def test_every_recruiting_opening_is_judged_in_the_one_call() -> None:
    """**One call per CV, however many openings.** The requirements of every
    recruiting opening are numbered in one run, and the model's answers place
    the CV: here the rules can settle nothing (Kafka and Spark are not parsed
    skills), so the only thing that can pick the data opening is the model's
    quote for Spark, requirement 1, the first of the second opening."""
    store = InMemoryObjectStore()
    llm = a_reader(Match(index=1, verdict=MatchVerdict.MATCHED, evidence="Spark jobs on EMR"))

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            data = await an_opening(mine, [requirement("Spark")], title="Data")
            await asyncio.sleep(0.002)
            # Newer, so listed first, which is why Spark is number 1.
            await an_opening(mine, [requirement("Kafka")], title="Streaming")
            application = await a_cv_without_an_opening(mine, store)

            await run_the_steps(db, mine, store, llm, application.id)

            assert application.job_id == data.id
            assert len(llm.asked) == 1
            prompt = llm.asked[0].prompt
            assert "0. [SKILL] Kafka" in prompt
            assert "1. [SKILL] Spark" in prompt
            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.matched_requirements == [
                {"label": "Spark", "evidence": "Spark jobs on EMR"}
            ]

    asyncio.run(check())


def test_a_cv_sent_to_an_opening_is_judged_against_that_one_only() -> None:
    store = InMemoryObjectStore()
    llm = a_reader()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            chosen = await an_opening(mine, [requirement("Kubernetes")])
            await an_opening(mine, [requirement("Elasticsearch")])
            name = await store.put(folder=CV_FOLDER, data=a_cv(), content_type="application/pdf")
            application = await applications.insert(
                mine,
                job_id=chosen.id,
                cv_file_name="priya.pdf",
                cv_storage_uri=name,
                cv_content_hash=uuid4().hex,
            )

            await run_the_steps(db, mine, store, llm, application.id)

            assert "Kubernetes" in llm.asked[0].prompt
            assert "Elasticsearch" not in llm.asked[0].prompt

    asyncio.run(check())


def test_a_required_match_counts_double_a_preferred_one() -> None:
    parsed = {
        "skills": [
            {"value": "Python", "evidence": "Python services"},
            {"value": "FastAPI", "evidence": "rewrote it in FastAPI"},
        ]
    }

    assert cv_screenings.fit([requirement("Python")], parsed, []) == 2
    assert cv_screenings.fit([requirement("Python", necessity="PREFERRED")], parsed, []) == 1
    assert (
        cv_screenings.fit(
            [requirement("Python"), requirement("FastAPI", necessity="PREFERRED")], parsed, []
        )
        == 3
    )
    # Not claimed on the CV and not answered: nothing, rather than a guess.
    assert cv_screenings.fit([requirement("Kubernetes")], parsed, []) == 0
    assert cv_screenings.fit([requirement("Python")], None, []) == 0


def test_a_model_match_with_a_quote_counts_toward_the_fit() -> None:
    """What the rules cannot settle, the model's quoted answer can, the same
    thing the screening would count as matched. Without a quote it is
    uncertain, and uncertain scores nothing."""
    kubernetes = requirement("Kubernetes")

    quoted = Resolved(kubernetes, MatchVerdict.MATCHED, "Ran the cluster on EKS")
    unsure = Resolved(kubernetes, MatchVerdict.UNCERTAIN)

    assert cv_screenings.fit([kubernetes], {"skills": []}, [quoted]) == 2
    assert cv_screenings.fit([kubernetes], {"skills": []}, [unsure]) == 0
