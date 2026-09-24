"""Pre-screening questions for an opening (T39.4).

What a fake model can prove is everything around the call: that the questions
are written by the same task that reads the requirements and from them, that
failing to write them costs the requirements nothing, what goes into the
prompt, and that they come back out of the column and the API as the HR will
read them. Whether a real model writes *good* questions is not a test here.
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
from app.features.hr_users.model import HrUser
from app.features.jobs import questions, service
from app.features.jobs import repository as jobs
from app.features.jobs.model import JobStatus, RequirementsStatus
from app.features.jobs.questions import (
    MAX_QUESTIONS,
    PrescreenQuestions,
    Question,
    QuestionCategory,
)
from app.features.jobs.requirements import (
    ExtractedRequirements,
    Necessity,
    Requirement,
    RequirementKind,
)
from tests.database import (
    PHRASE,
    committing_api,
    post_open_job,
    prepare_test_database,
    register_hr,
    transaction,
)

EMAIL = "asha@northwind.test"
JD = "Backend engineer. 3+ years of Go and PostgreSQL. Based in Pune."

GO = Requirement(
    kind=RequirementKind.SKILL,
    label="Go",
    necessity=Necessity.REQUIRED,
    alternatives=[],
    minimum_years=None,
)
READ = ExtractedRequirements(requirements=[GO])
WRITTEN = PrescreenQuestions(
    questions=[
        Question(category=QuestionCategory.HR, text="What draws you to this role?"),
        Question(
            category=QuestionCategory.COMMUNICATION,
            text="Explain a service you built to somebody outside engineering.",
        ),
        Question(
            category=QuestionCategory.TECHNICAL,
            text="Walk me through the last Go service you ran in production.",
        ),
    ]
)


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _a_job(scope: Scope) -> Any:
    return await jobs.insert(
        scope, title="Backend Engineer", description=JD, status=JobStatus.DRAFT
    )


def _scripted(*answers: Any) -> FakeLlmClient:
    llm = FakeLlmClient()
    llm.script(*answers)
    return llm


async def _stored(db: AsyncSession, scope: Scope, job_id: Any) -> Any:
    await db.flush()
    db.expunge_all()
    return await jobs.get_by_id(scope, job_id)


def test_the_questions_are_written_after_the_requirements_and_from_them() -> None:
    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await _a_job(scope)
            llm = _scripted(READ, WRITTEN)

            await service.extract_requirements(db, scope, llm, job.id)

            stored = await _stored(db, scope, job.id)
            assert stored.requirements_status == RequirementsStatus.READY
            assert stored.prescreen_questions == [
                {"category": "HR", "text": "What draws you to this role?"},
                {
                    "category": "COMMUNICATION",
                    "text": "Explain a service you built to somebody outside engineering.",
                },
                {
                    "category": "TECHNICAL",
                    "text": "Walk me through the last Go service you ran in production.",
                },
            ]
            # Second call, with the requirements just read in it.
            second = llm.asked[1]
            assert second.prompt_version == questions.PROMPT_VERSION
            assert '"label": "Go"' in second.prompt
            assert JD in second.prompt

    asyncio.run(check())


def test_questions_that_cannot_be_written_cost_the_requirements_nothing() -> None:
    """Worth having, not worth losing the requirements over: the fake with only
    the requirements scripted refuses the second call, the way a model that
    went away would."""

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await _a_job(scope)

            await service.extract_requirements(db, scope, _scripted(READ), job.id)

            stored = await _stored(db, scope, job.id)
            assert stored.requirements_status == RequirementsStatus.READY
            assert [item["label"] for item in stored.requirements] == ["Go"]
            # Not written, which is not the same as "nothing to ask".
            assert stored.prescreen_questions is None

    asyncio.run(check())


def test_the_prompt_ships_and_nothing_is_left_unfilled() -> None:
    prompt = load_prompt(questions.PROMPT_NAME, questions.PROMPT_VERSION)

    rendered = questions.render(
        prompt.text,
        title="Backend Engineer {not a placeholder}",
        description=JD,
        requirements=[GO.model_dump(mode="json")],
    )

    assert "{{" not in rendered
    assert "Backend Engineer {not a placeholder}" in rendered
    assert '"necessity": "REQUIRED"' in rendered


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


def test_the_opening_carries_its_questions_and_none_until_they_are_written() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _sign_in(client, db)
            job_id = (await post_open_job(client, _A_JOB)).json()["id"]

            before = (await client.get(f"/jobs/{job_id}")).json()
            assert before["prescreenQuestions"] is None

            stored = await jobs.get_by_id(Scope(db, hr_user_id), UUID(job_id))
            assert stored is not None
            stored.prescreen_questions = [{"category": "HR", "text": "Why this role?"}]
            await db.commit()

            after = await client.get(f"/jobs/{job_id}")

            assert after.status_code == HTTPStatus.OK
            assert after.json()["prescreenQuestions"] == [
                {"category": "HR", "text": "Why this role?"}
            ]

    asyncio.run(check())


_A_JOB: dict[str, Any] = {
    "title": "Backend Engineer",
    "description": JD,
    "department": "Engineering",
    "location": "Pune",
    "salaryMinLpa": "18.00",
    "salaryMaxLpa": "24.00",
}


async def _sign_in(client: AsyncClient, db: AsyncSession) -> UUID:
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()

    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
    return hr_user_id
