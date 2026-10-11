"""One uploaded CV, all the way to a decision (T17.3).

The two worker steps composed as the task composes them: text out of the file,
then one model call that reads the candidate and judges the requirements, and
the decision made from that answer in code. Everything above this tests a
layer; this tests that the layers are wired to each other and that the row the
HR's screen reads ends up in the state it expects.

**The task registered here is the one `POST /jobs/{id}/applications` has been
enqueuing since T14.1.** Until this sub-task nothing answered to the name and
every uploaded CV sat at UPLOADED, so what is worth checking is the whole
journey: the status the list polls on (T14.2), the columns the candidate table
shows (T14.4), and the three lists the screening card renders (T14.5).

The model is the fake. What a real one decides about a real CV is **T18's** to
measure, and nothing standing in front of a script can say a word about it.
"""

import asyncio
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.llm import FakeLlmClient, InvalidOutputError, ModelUnavailableError
from app.core.ownership import Scope
from app.core.storage import InMemoryObjectStore
from app.features.applications import candidates
from app.features.applications import repository as applications
from app.features.applications.candidates import CvReading, Detail, Experience, ParsedCandidate
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.service import CV_FOLDER, extract_cv_text, screen_cv
from app.features.cv_screenings import policy
from app.features.cv_screenings.matching import Match, MatchVerdict
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.hr_users import service as hr_users
from app.features.hr_users.service import Usage
from app.features.jobs import repository as jobs
from app.features.jobs.model import JobStatus
from tests.cv_worker import worker_session
from tests.database import prepare_test_database
from tests.pdfs import pdf, text_at

CV_LINES = [
    "Priya Sharma, Backend Engineer, Pune",
    "priya.sharma@example.test  +91 98201 34567",
    "Flipkart, 2019 to 2024. Owned the partner-facing REST API and rewrote",
    "the catalogue service in FastAPI, on a PostgreSQL schema I designed.",
    "Browserstack, 2017 to 2019. Python services and internal tooling.",
]


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def a_cv() -> bytes:
    return pdf([text_at([(60, 760 - index * 18, line) for index, line in enumerate(CV_LINES)])])


def requirement(label: str, **extra: Any) -> dict[str, Any]:
    return {
        "kind": "SKILL",
        "label": label,
        "necessity": "REQUIRED",
        "alternatives": [],
        "minimum_years": None,
        **extra,
    }


def a_candidate(**overrides: Any) -> ParsedCandidate:
    fields: dict[str, Any] = {
        "name": Detail(value="Priya Sharma", evidence="Priya Sharma, Backend Engineer"),
        "email": Detail(value="priya.sharma@example.test", evidence="priya.sharma@example.test"),
        "phone_number": Detail(value="+91 98201 34567", evidence="+91 98201 34567"),
        "current_role": Detail(value="Backend Engineer", evidence="Backend Engineer"),
        "location": Detail(value="Pune", evidence="Priya Sharma, Backend Engineer, Pune"),
        "country": Detail(value="IN", evidence="Pune"),
        "total_experience": Experience(years=5.2, evidence="Flipkart, 2019 to 2024"),
        "skills": [
            Detail(value="Python", evidence="Python services and internal tooling"),
            Detail(value="FastAPI", evidence="rewrote the catalogue service in FastAPI"),
            Detail(value="PostgreSQL", evidence="on a PostgreSQL schema I designed"),
        ],
        **overrides,
    }
    return ParsedCandidate(**fields)


def reading(candidate: ParsedCandidate | None = None, *matches: Match) -> CvReading:
    """The one call's answer: the candidate, and a verdict per requirement by
    its number in the opening's list."""
    return CvReading(candidate=candidate or a_candidate(), matches=list(matches))


async def an_upload(
    scope: Scope,
    store: InMemoryObjectStore,
    requirements: list[dict[str, Any]],
    *,
    bar: int | None = None,
) -> Application:
    """An opening with requirements, and one CV sitting where the worker finds it."""
    job = await jobs.insert(
        scope,
        title=f"Senior Backend Engineer {uuid4()}",
        description="Python and PostgreSQL, four years or more.",
        status=JobStatus.OPEN,
    )
    job.requirements = requirements
    if bar is not None:
        job.min_match_percent = bar
    name = await store.put(folder=CV_FOLDER, data=a_cv(), content_type="application/pdf")
    return await applications.insert(
        scope,
        job_id=job.id,
        cv_file_name="priya.pdf",
        cv_storage_uri=name,
        cv_content_hash=uuid4().hex,
    )


async def run_the_steps(db: Any, scope: Scope, store: Any, llm: Any, app_id: Any) -> None:
    """Exactly what `screen_application_task` does, minus the sessions.

    The task's own job is opening one session per step and committing, which
    the rolled-back harness cannot show and which `test_task_reliability.py`
    covers for the queue. What matters here is the order and the hand-off.
    """
    await extract_cv_text(db, scope, store, app_id)
    await screen_cv(db, scope, llm, app_id)


def test_a_cv_that_meets_the_opening_comes_out_a_pass() -> None:
    """The whole journey, and every screen's worth of it: the status the list
    polls on, the columns the candidate table shows, the lists the card
    renders."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    llm.script(
        # The rules leave the experience to the model (T18a.3): five years
        # overall clears a four-year minimum and says nothing about four years
        # of *this*, so the model's reading of the requirement is used. AWS is
        # preferred and absent, which never stops a PASS.
        reading(
            a_candidate(),
            Match(index=0, verdict=MatchVerdict.MATCHED, evidence="Flipkart, 2019 to 2024"),
            Match(index=3, verdict=MatchVerdict.MISSING, evidence=""),
        )
    )

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(
                mine,
                store,
                [
                    requirement("4 years", kind="EXPERIENCE", minimum_years=4),
                    requirement("Python"),
                    requirement("FastAPI"),
                    requirement("AWS", necessity="PREFERRED"),
                ],
            )

            await run_the_steps(db, mine, store, llm, application.id)

            # T14.2's list and T14.4's poll both read this.
            # A PASS moves on to the telephonic round by itself (D23).
            assert application.status == ApplicationStatus.TELEPHONIC_ROUND
            # T14.4's table reads these.
            assert application.candidate_name == "Priya Sharma"
            assert application.candidate_email == "priya.sharma@example.test"
            # And the text is on the row for T19 to show.
            assert application.cv_parsed_text is not None
            assert "Flipkart" in application.cv_parsed_text

            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == ScreeningDecision.PASS
            # T14.5's card reads these three, as `{label, evidence}`.
            assert [item["label"] for item in screening.matched_requirements] == [
                "4 years",
                "Python",
                "FastAPI",
            ]
            assert all(item["evidence"] for item in screening.matched_requirements)
            assert [item["label"] for item in screening.missing_requirements] == ["AWS"]
            assert screening.reason
            # D17, stored with the decision: three required items matched (6)
            # and the preferred AWS not shown (0 of 1), 6 of 7.
            assert screening.match_percent == 86

    asyncio.run(check())


def test_a_candidate_short_of_the_minimum_is_rejected_on_the_arithmetic() -> None:
    """The one rejection this product makes, end to end."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    llm.script(
        reading(
            a_candidate(total_experience=Experience(years=2.1, evidence="Infosys, 2022 to 2024"))
        )
    )

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(
                mine, store, [requirement("4 years", kind="EXPERIENCE", minimum_years=4)]
            )

            await run_the_steps(db, mine, store, llm, application.id)

            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == ScreeningDecision.REJECT
            assert "2.1 years" in screening.reason
            assert application.status == ApplicationStatus.SCREENED

    asyncio.run(check())


def test_what_the_rules_could_not_settle_is_taken_from_the_model() -> None:
    """The seam between the two layers, in place: AWS is not in the parsed
    skills, so the rules leave it unknown, and the model's answer about it,
    from the same call that read the candidate, lands on the row with the
    quote it was matched on."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    llm.script(
        reading(
            a_candidate(),
            Match(index=1, verdict=MatchVerdict.MATCHED, evidence="Deployed on AWS ECS"),
        )
    )

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(mine, store, [requirement("Python"), requirement("AWS")])

            await run_the_steps(db, mine, store, llm, application.id)

            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == ScreeningDecision.PASS
            assert {item["label"] for item in screening.matched_requirements} == {"Python", "AWS"}
            aws = next(item for item in screening.matched_requirements if item["label"] == "AWS")
            assert aws["evidence"] == "Deployed on AWS ECS"
            # A model ran, so the row says which and under what prompt (T12).
            assert screening.model_name == "fake"
            assert screening.prompt_version == candidates.PROMPT_VERSION

    asyncio.run(check())


def test_the_model_cannot_overrule_what_the_rules_settled() -> None:
    """The model is asked about every requirement, because the rules run on
    facts the same call returns, but **what arithmetic settled stays
    settled**. Python is a parsed skill, so it is matched on the CV's own words
    whatever the model says about it."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    llm.script(reading(a_candidate(), Match(index=0, verdict=MatchVerdict.MISSING, evidence="")))

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(mine, store, [requirement("Python")])

            await run_the_steps(db, mine, store, llm, application.id)

            # One call per CV, whatever the opening asks for.
            assert len(llm.asked) == 1
            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == ScreeningDecision.PASS
            assert screening.matched_requirements == [
                {"label": "Python", "evidence": "Python services and internal tooling"}
            ]

    asyncio.run(check())


def test_an_unreadable_cv_never_reaches_the_model_or_the_policy() -> None:
    """`extract_cv_text` already sent it to a person (T15.2). The second step
    runs and does nothing, which is what makes the task safe to write as two
    steps in a row."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            job = await jobs.insert(
                mine,
                title=f"Senior Backend Engineer {uuid4()}",
                description="Python.",
                status=JobStatus.OPEN,
            )
            job.requirements = [requirement("Python")]
            # A scan: pages, no text.
            name = await store.put(folder=CV_FOLDER, data=pdf([""]), content_type="application/pdf")
            application = await applications.insert(
                mine,
                job_id=job.id,
                cv_file_name="scan.pdf",
                cv_storage_uri=name,
                cv_content_hash=uuid4().hex,
            )

            await run_the_steps(db, mine, store, llm, application.id)

            # One screening, the REVIEW that T15.2 wrote, not a second one.
            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == ScreeningDecision.REVIEW
            assert "could not read" in screening.reason
            assert llm.asked == []

    asyncio.run(check())


def test_a_file_the_model_says_is_not_a_cv_is_skipped_and_given_back() -> None:
    """An offer letter uploaded with the CVs (2026-10-05): no screening, no
    candidate on the row, no interview, and the CV it took is returned."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    llm.script(
        CvReading(
            document=candidates.Document(is_cv=False, what_it_is="an offer letter"),
            candidate=a_candidate(),
            matches=[Match(index=0, verdict=MatchVerdict.MATCHED, evidence="Python services")],
        )
    )

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(mine, store, [requirement("Python")])
            assert await hr_users.claim(db, mine.hr_user_id, Usage.CVS, 1, 10)

            await run_the_steps(db, mine, store, llm, application.id)

            assert application.status == ApplicationStatus.NOT_A_CV
            assert application.failure_reason == (
                "This looks like an offer letter, not a CV, so it was skipped."
            )
            assert application.candidate_name is None
            assert application.cv_parsed_data is None
            assert (await db.scalars(select(CvScreening))).all() == []
            assert await hr_users.used(db, mine.hr_user_id, Usage.CVS) == 0

    asyncio.run(check())


def test_the_opening_s_own_job_description_is_skipped_without_asking_the_model() -> None:
    """The likeliest wrong file, caught in code, so it costs no model call."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    description = " ".join(CV_LINES)

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(mine, store, [requirement("Python")])
            assert application.job_id is not None
            job = await jobs.get_by_id(mine, application.job_id)
            assert job is not None
            job.description = f"About the role. {description} Apply by Friday."

            await run_the_steps(db, mine, store, llm, application.id)

            assert application.status == ApplicationStatus.NOT_A_CV
            assert application.failure_reason is not None
            assert application.failure_reason.startswith("This looks like the job description of")
            assert llm.asked == []

    asyncio.run(check())


def test_a_cv_quoting_a_few_lines_of_the_job_description_is_still_a_cv() -> None:
    text = "\n".join(CV_LINES)
    assert not candidates.copies_job_description(text, f"We want {CV_LINES[2]} and more.")
    assert candidates.copies_job_description(text, f"Intro. {text} Apply now.")


def test_an_opening_with_no_requirements_reviews_rather_than_passes() -> None:
    """T13 may not have read the description yet, or the HR may have saved an
    empty list. Either way there is nothing to screen against, and passing
    everybody would be worse than saying so."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    llm.script(reading())

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(mine, store, [])

            await run_the_steps(db, mine, store, llm, application.id)

            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == ScreeningDecision.REVIEW
            assert "does not list any requirements" in screening.reason

    asyncio.run(check())


def test_running_the_steps_again_does_not_screen_a_second_time() -> None:
    """A Redis stream redelivers a message whose worker died, so the task runs
    twice. The claim is the row's own status (T11.2a), a SCREENED application
    is not claimable, and a second run must not pay for a second model call or
    write a decision nobody asked for."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    llm.script(reading())

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(mine, store, [requirement("Python")])
            await run_the_steps(db, mine, store, llm, application.id)
            calls = len(llm.asked)

            await run_the_steps(db, mine, store, llm, application.id)

            assert len((await db.scalars(select(CvScreening))).all()) == 1
            assert len(llm.asked) == calls

    asyncio.run(check())


class ModelDown(FakeLlmClient):
    """A provider that is down: every call times out, after the SDK's retries."""

    async def complete(self, **_: Any) -> Any:
        raise ModelUnavailableError("the model could not be reached: APITimeoutError")


def test_a_model_outage_is_retried_rather_than_recorded_as_a_review() -> None:
    """An outage used to be swallowed: every requirement uncertain, the CV a
    REVIEW, no retry. It now reaches the queue, which tries again later, and
    the CV is still in flight for that attempt to claim."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    llm.script(reading())

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(mine, store, [requirement("Python")])

            with pytest.raises(ModelUnavailableError):
                await run_the_steps(db, mine, store, ModelDown(), application.id)
            assert application.status == ApplicationStatus.PROCESSING
            assert (await db.scalars(select(CvScreening))).all() == []

            await run_the_steps(db, mine, store, llm, application.id)

            assert application.status != ApplicationStatus.PROCESSING
            assert len((await db.scalars(select(CvScreening))).all()) == 1

    asyncio.run(check())


class ModelOutOfShape(FakeLlmClient):
    """A provider that answers, but never in the shape asked for."""

    async def complete(self, **_: Any) -> Any:
        raise InvalidOutputError("the answer did not match the schema")


@pytest.mark.parametrize("bar", [60, 50])
def test_a_cv_the_model_could_not_read_is_left_to_a_person_whatever_the_bar(bar: int) -> None:
    """Everything the rules could not settle is uncertain then, and half credit
    for each came to 50%: a REJECT under a bar of 60, and under 50 a PASS that
    moved the candidate to a phone screen. With no % the REVIEW stands."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(
                mine, store, [requirement("Python"), requirement("AWS")], bar=bar
            )

            await run_the_steps(db, mine, store, ModelOutOfShape(), application.id)

            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.match_percent is None
            assert policy.against_bar(screening.decision, None, bar) == ScreeningDecision.REVIEW
            assert application.status == ApplicationStatus.SCREENED

    asyncio.run(check())


def test_another_hrs_application_cannot_be_screened_by_pointing_a_task_at_it() -> None:
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    llm.script(reading())

    async def check() -> None:
        async with worker_session() as (db, mine, theirs):
            application = await an_upload(mine, store, [requirement("Python")])

            await run_the_steps(db, theirs, store, llm, application.id)

            assert application.status == ApplicationStatus.UPLOADED
            assert (await db.scalars(select(CvScreening))).all() == []

    asyncio.run(check())


def test_the_worker_registers_the_task_every_upload_queues() -> None:
    """The line this whole sub-task is for. Asserted against the name
    `POST /jobs/{id}/applications` enqueues, so a rename on either side fails
    here rather than in production as a CV that never moves."""
    from app.features.applications.screening import SCREENING_TASK
    from app.features.applications.tasks import screen_application_task

    task = screen_application_task(lambda: None, InMemoryObjectStore(), FakeLlmClient())  # type: ignore[arg-type]

    assert SCREENING_TASK == "screen_application"
    assert callable(task)


def test_a_screening_records_every_column_the_history_needs() -> None:
    """T19 shows the history and T18 measures it. A row that cannot be
    attributed to a prompt is a row neither of them can use."""
    store = InMemoryObjectStore()
    llm = FakeLlmClient()
    llm.script(reading(a_candidate(), Match(index=0, verdict=MatchVerdict.MISSING, evidence="")))

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_upload(
                mine, store, [requirement("Kubernetes"), requirement("Python")]
            )

            await run_the_steps(db, mine, store, llm, application.id)

            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.application_id == application.id
            assert screening.hr_user_id == mine.hr_user_id
            assert screening.decision == ScreeningDecision.REVIEW
            assert [item["label"] for item in screening.missing_requirements] == ["Kubernetes"]
            assert [item["label"] for item in screening.matched_requirements] == ["Python"]
            assert screening.uncertain_requirements == []
            assert screening.model_name == "fake"
            assert screening.prompt_version == candidates.PROMPT_VERSION
            assert screening.created_at is not None

    asyncio.run(check())
