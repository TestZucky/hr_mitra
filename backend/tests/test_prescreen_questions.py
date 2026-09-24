"""Pre-screening questions for one candidate, written when the HR asks.

What a fake model can prove is everything around the call: that reading a job
description no longer writes any, that pressing the button writes them from
this candidate's CV — as data — and what their screening left open, that a
model that does not answer costs nothing and says so, and that they come back
out of the column and the API as the HR will read them. Whether a real model
writes *good* questions is not a test here.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm import FakeLlmClient, load_prompt
from app.core.ownership import Scope
from app.features.applications import questions
from app.features.applications import repository as applications
from app.features.applications.model import ApplicationStatus
from app.features.applications.questions import (
    MAX_QUESTIONS,
    PrescreenQuestions,
    Question,
    QuestionCategory,
)
from app.features.cv_screenings import service as cv_screenings
from app.features.cv_screenings.model import ScreeningDecision
from app.features.hr_users.model import HrUser
from app.features.jobs import repository as jobs
from app.features.jobs import requirements, service
from app.features.jobs.model import JobStatus
from app.features.jobs.requirements import (
    ExtractedRequirements,
    Necessity,
    Requirement,
    RequirementKind,
)
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr, transaction

EMAIL = "asha@northwind.test"
JD = "Backend engineer. 3+ years of Go and PostgreSQL. Based in Pune."
CV = "Priya Sharma\nBackend Engineer at Flipkart, 2019 to 2024. Go services on PostgreSQL."

GO = Requirement(
    kind=RequirementKind.SKILL,
    label="Go",
    necessity=Necessity.REQUIRED,
    alternatives=[],
    minimum_years=None,
)
WRITTEN = PrescreenQuestions(
    questions=[
        Question(category=QuestionCategory.HR, text="What draws you to this role?"),
        Question(
            category=QuestionCategory.COMMUNICATION,
            text="Explain the Flipkart service you built to somebody outside engineering.",
        ),
        Question(
            category=QuestionCategory.TECHNICAL,
            text="How did you run PostgreSQL migrations on your Go services?",
        ),
    ]
)


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_reading_a_job_description_is_one_call_and_writes_no_questions() -> None:
    """The questions moved to the candidate. What is left of reading a JD is
    one call, with no reasoning: copying a list out of a document is not
    working anything out, and the thinking was 34 s of a 37 s call."""
    llm = FakeLlmClient()
    llm.script(ExtractedRequirements(requirements=[GO]))

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await jobs.insert(
                scope, title="Backend Engineer", description=JD, status=JobStatus.DRAFT
            )

            await service.extract_requirements(db, scope, llm, job.id)

    asyncio.run(check())

    (asked,) = llm.asked
    assert asked.prompt_version == requirements.PROMPT_VERSION
    assert asked.reasoning_effort == "none"


def test_the_prompt_ships_and_nothing_is_left_unfilled() -> None:
    prompt = load_prompt(questions.PROMPT_NAME, questions.PROMPT_VERSION)

    rendered = questions.render(
        prompt.text,
        title="Backend Engineer {not a placeholder}",
        description=JD,
        requirements=[GO.model_dump(mode="json")],
        unsettled=["Kubernetes", "AWS"],
    )

    assert "{{" not in rendered
    assert "Backend Engineer {not a placeholder}" in rendered
    assert '"necessity": "REQUIRED"' in rendered
    assert "Left open by the screening: Kubernetes, AWS" in rendered


def test_blank_questions_are_dropped_and_a_runaway_answer_is_cut() -> None:
    answer = PrescreenQuestions(
        questions=[Question(category=QuestionCategory.HR, text="   ")]
        + [
            Question(category=QuestionCategory.TECHNICAL, text=f"  Question {n}?  ")
            for n in range(MAX_QUESTIONS + 5)
        ]
    )

    kept = questions.usable(answer)

    assert len(kept) == MAX_QUESTIONS
    assert kept[0] == {"category": "TECHNICAL", "text": "Question 0?"}


class TestAskingForThem:
    def test_pressing_the_button_writes_them_for_this_candidate(self) -> None:
        llm = FakeLlmClient()
        llm.script(WRITTEN)

        async def check() -> None:
            async with committing_api(llm=llm) as (client, db):
                scope = Scope(db, await _sign_in(client, db))
                application_id = await _a_screened_candidate(scope, db, missing=["Kubernetes"])

                before = await client.get(f"/applications/{application_id}")
                assert before.json()["prescreenQuestions"] is None

                answered = await client.post(f"/applications/{application_id}/prescreen-questions")

                assert answered.status_code == HTTPStatus.OK
                assert answered.json()["prescreenQuestions"] == [
                    {"category": "HR", "text": "What draws you to this role?"},
                    {
                        "category": "COMMUNICATION",
                        "text": "Explain the Flipkart service you built to somebody outside "
                        "engineering.",
                    },
                    {
                        "category": "TECHNICAL",
                        "text": "How did you run PostgreSQL migrations on your Go services?",
                    },
                ]
                # Kept, so the page shows them next time without asking again.
                again = await client.get(f"/applications/{application_id}")
                assert again.json()["prescreenQuestions"] == answered.json()["prescreenQuestions"]

        asyncio.run(check())

        (asked,) = llm.asked
        # The CV as its own message, never spliced into the prompt (T16.2).
        assert asked.data == CV
        assert "Priya Sharma" not in asked.prompt
        # Written from the opening and what this screening left open.
        assert JD in asked.prompt
        assert "Left open by the screening: Kubernetes" in asked.prompt
        assert asked.reasoning_effort == questions.REASONING_EFFORT

    def test_a_model_that_does_not_answer_writes_nothing_and_says_so(self) -> None:
        """503, not 500: the model being away is an operational condition, and
        pressing the button again is the whole of what to do."""

        async def check() -> None:
            # Nothing scripted, so the fake refuses rather than inventing.
            async with committing_api(llm=FakeLlmClient()) as (client, db):
                scope = Scope(db, await _sign_in(client, db))
                application_id = await _a_screened_candidate(scope, db)

                answered = await client.post(f"/applications/{application_id}/prescreen-questions")

                assert answered.status_code == HTTPStatus.SERVICE_UNAVAILABLE
                assert answered.json()["code"] == "QUESTIONS_UNAVAILABLE"
                after = await client.get(f"/applications/{application_id}")
                assert after.json()["prescreenQuestions"] is None

        asyncio.run(check())

    def test_a_cv_still_being_screened_is_refused(self) -> None:
        """The questions lean on what the screening left open, so there is
        nothing to write from until it has finished."""
        llm = FakeLlmClient()

        async def check() -> None:
            async with committing_api(llm=llm) as (client, db):
                scope = Scope(db, await _sign_in(client, db))
                application_id = await _a_screened_candidate(
                    scope, db, status=ApplicationStatus.PROCESSING
                )

                answered = await client.post(f"/applications/{application_id}/prescreen-questions")

                assert answered.status_code == HTTPStatus.CONFLICT
                assert answered.json()["code"] == "ALREADY_SCREENING"

        asyncio.run(check())

        assert llm.asked == []

    def test_another_hrs_candidate_is_not_found(self) -> None:
        llm = FakeLlmClient()

        async def check() -> None:
            async with committing_api(llm=llm) as (client, db):
                await _sign_in(client, db)
                theirs = Scope(db, await register_hr(db, "someone@else.test"))
                application_id = await _a_screened_candidate(theirs, db)

                answered = await client.post(f"/applications/{application_id}/prescreen-questions")

                assert answered.status_code == HTTPStatus.NOT_FOUND

        asyncio.run(check())

        assert llm.asked == []


async def _a_screened_candidate(
    scope: Scope,
    db: AsyncSession,
    *,
    missing: list[str] | None = None,
    status: ApplicationStatus = ApplicationStatus.SCREENED,
) -> UUID:
    """An opening, a CV in it that has been read, and — once screened — the
    screening, with `missing` as what it left open."""
    job = await jobs.insert(scope, title="Backend Engineer", description=JD, status=JobStatus.OPEN)
    job.requirements = [GO.model_dump(mode="json")]
    application = await applications.insert(
        scope,
        job_id=job.id,
        cv_file_name="priya.pdf",
        cv_storage_uri="cvs/priya",
        cv_content_hash="priya",
    )
    application.cv_parsed_text = CV
    application.status = status
    if status == ApplicationStatus.SCREENED:
        await cv_screenings.record(
            scope,
            application_id=application.id,
            decision=ScreeningDecision.REVIEW,
            reason="A person should decide this one.",
            matched=[{"label": "Go", "evidence": "Go services on PostgreSQL."}],
            missing=[{"label": label, "evidence": None} for label in missing or []],
        )
    await db.commit()
    return application.id


async def _sign_in(client: AsyncClient, db: AsyncSession) -> Any:
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()

    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
    return hr_user_id
