"""Reading requirements out of a job description (T13.1).

**What a fake model can and cannot prove.** Scripting the answer says nothing
about whether a real model reads a JD correctly, that is T18's evaluation set,
and no test here pretends otherwise. What these do prove is everything around
the call: that the TDD's sample JD produces requirements the rest of the product
can read back out of PostgreSQL, that a model which fails leaves the job in a
state the HR can act on rather than a half-filled one, that the worker cannot be
pointed at somebody else's opening, and that the task is really put on the queue.

Against a real database, because `requirements` is JSONB and the question is
what comes back out of the column, not what a fake session was handed.
"""

import asyncio
import io
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any, cast
from uuid import UUID

import pytest
from docx import Document
from fastapi import BackgroundTasks
from httpx import AsyncClient
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.llm import (
    Completion,
    FakeLlmClient,
    LlmError,
    PromptNotFoundError,
    ReasoningEffort,
    load_prompt,
)
from app.core.ownership import Scope
from app.core.pay import SalaryPeriod
from app.core.queue import STREAM_NAME, TaskQueue, create_broker
from app.core.redis import create_redis_client
from app.core.storage import InMemoryObjectStore
from app.features.hr_users.model import HrUser
from app.features.jobs import repository as jobs
from app.features.jobs import requirements, service
from app.features.jobs.model import JobStatus, RequirementsStatus, WorkMode
from app.features.jobs.requirements import (
    ExtractedRequirements,
    Necessity,
    Requirement,
    RequirementKind,
)
from app.features.jobs.resource import RequirementBody
from tests.database import (
    PHRASE,
    TEST_DATABASE_URL,
    TEST_REDIS_URL,
    committing_api,
    emptied_redis,
    prepare_test_database,
    register_hr,
    transaction,
)

EMAIL = "asha@northwind.test"

# The job description from the TDD's V1 journey, as the HR types it.
SAMPLE_JD = """4+ years experience
Python
REST APIs
SQL
FastAPI / Flask / Django
AWS preferred
Location: Pune"""

# What the TDD says that JD means, and what T17's rules will be run against.
SAMPLE_REQUIREMENTS = ExtractedRequirements(
    requirements=[
        Requirement(
            kind=RequirementKind.EXPERIENCE,
            label="4+ years experience",
            necessity=Necessity.REQUIRED,
            alternatives=[],
            minimum_years=4,
        ),
        Requirement(
            kind=RequirementKind.SKILL,
            label="Python",
            necessity=Necessity.REQUIRED,
            alternatives=[],
            minimum_years=None,
        ),
        Requirement(
            kind=RequirementKind.SKILL,
            label="REST APIs",
            necessity=Necessity.REQUIRED,
            alternatives=[],
            minimum_years=None,
        ),
        Requirement(
            kind=RequirementKind.SKILL,
            label="SQL",
            necessity=Necessity.REQUIRED,
            alternatives=[],
            minimum_years=None,
        ),
        # The one the shape exists for: any one of the three will do, so it is
        # a single requirement and not three a candidate has to meet.
        Requirement(
            kind=RequirementKind.SKILL,
            label="FastAPI, Flask or Django",
            necessity=Necessity.REQUIRED,
            alternatives=["FastAPI", "Flask", "Django"],
            minimum_years=None,
        ),
        Requirement(
            kind=RequirementKind.SKILL,
            label="AWS",
            necessity=Necessity.PREFERRED,
            alternatives=[],
            minimum_years=None,
        ),
        Requirement(
            kind=RequirementKind.LOCATION,
            label="Pune",
            necessity=Necessity.REQUIRED,
            alternatives=[],
            minimum_years=None,
        ),
    ]
)

# What the HR writes by hand while the model is still thinking (T13.2).
HAND_WRITTEN = ExtractedRequirements(
    requirements=[
        Requirement(
            kind=RequirementKind.SKILL,
            label="Go",
            necessity=Necessity.REQUIRED,
            alternatives=[],
            minimum_years=None,
        )
    ]
)

A_JOB: dict[str, Any] = {
    "title": "Python Developer",
    "description": SAMPLE_JD,
    "department": "Engineering",
    "location": "Pune",
    "workMode": "HYBRID",
    "salaryPeriod": "YEAR",
    "salaryMin": 1800000,
    "salaryMax": 2400000,
    "experience": "4 to 7 years",
    "noticePeriod": "60 days",
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _a_job(db: AsyncSession, scope: Scope, description: str = SAMPLE_JD) -> Any:
    return await jobs.insert(
        scope,
        title="Python Developer",
        description=description,
        status=JobStatus.DRAFT,
    )


def _scripted(*answers: BaseModel) -> FakeLlmClient:
    llm = FakeLlmClient()
    llm.script(*answers)
    return llm


def test_the_sample_jd_becomes_requirements_the_product_can_read_back() -> None:
    """The story's first acceptance criterion, through the column it lands in.

    Re-read after the write rather than asserted on the object in memory: the
    column is JSONB, so what matters is what PostgreSQL gives back, which is
    where an enum that did not serialise or a float that came back as a string
    would show up.
    """

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await _a_job(db, scope)

            await service.extract_requirements(db, scope, _scripted(SAMPLE_REQUIREMENTS), job.id)
            await db.flush()
            # Dropped from the identity map, so the read below is a SELECT
            # against PostgreSQL rather than the object still in memory.
            # `expire()` would do it lazily, which under asyncio is IO in a
            # place that cannot await.
            db.expunge_all()

            stored = await jobs.get_by_id(scope, job.id)
            assert stored is not None
            assert stored.requirements_status == RequirementsStatus.READY
            assert stored.requirements is not None
            read_back = [Requirement.model_validate(item) for item in stored.requirements]
            assert read_back == SAMPLE_REQUIREMENTS.requirements

            # The four the TDD names, in the terms T17.1 will ask its questions
            # in: a minimum of four years, Pune, AWS preferred rather than
            # required, and one entry for the three frameworks.
            by_kind = {item.kind: item for item in read_back}
            assert by_kind[RequirementKind.EXPERIENCE].minimum_years == 4
            assert by_kind[RequirementKind.LOCATION].label == "Pune"
            preferred = [item.label for item in read_back if item.necessity == Necessity.PREFERRED]
            assert preferred == ["AWS"]
            alternatives = [item.alternatives for item in read_back if item.alternatives]
            assert alternatives == [["FastAPI", "Flask", "Django"]]

    asyncio.run(check())


def test_a_model_that_fails_leaves_the_job_flagged_and_empty() -> None:
    """The other half of the criterion: nothing half-filled.

    The fake with nothing scripted is the failure, it refuses rather than
    inventing an answer, which is what a timeout or a refusal looks like from
    here.
    """

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await _a_job(db, scope)

            await service.extract_requirements(db, scope, FakeLlmClient(), job.id)
            await db.flush()
            db.expunge_all()

            stored = await jobs.get_by_id(scope, job.id)
            assert stored is not None
            assert stored.requirements_status == RequirementsStatus.FAILED
            # Empty, not a partial list, and FAILED, so the screen can say so
            # rather than showing an opening with no requirements as though
            # that were the answer.
            assert stored.requirements is None

    asyncio.run(check())


def test_a_correction_the_hr_made_survives_a_failed_re_extraction() -> None:
    """Why the failure path leaves the column alone instead of clearing it.

    A description edited after the HR fixed the requirements by hand (T13.2)
    queues another extraction, which puts the job back to PENDING with the old
    list still on it. If that extraction fails, wiping what they wrote would
    lose work nobody could get back, the flag is what says the list is stale.
    """

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await _a_job(db, scope)
            corrected = requirements.usable(SAMPLE_REQUIREMENTS)
            job.requirements = corrected
            job.requirements_status = RequirementsStatus.PENDING

            await service.extract_requirements(db, scope, FakeLlmClient(), job.id)
            await db.flush()
            db.expunge_all()

            stored = await jobs.get_by_id(scope, job.id)
            assert stored is not None
            assert stored.requirements == corrected
            assert stored.requirements_status == RequirementsStatus.FAILED

    asyncio.run(check())


def test_a_task_cannot_read_another_hrs_job() -> None:
    """The worker holds a scope like everything else, so a task carrying
    somebody else's job id reaches nothing, and asks the model nothing, which
    is what the untouched script shows."""

    async def check() -> None:
        async with transaction() as db:
            mine = Scope(db, await register_hr(db, EMAIL))
            theirs = Scope(db, await register_hr(db, "raj@southwind.test"))
            job = await _a_job(db, mine)
            llm = _scripted(SAMPLE_REQUIREMENTS)

            await service.extract_requirements(db, theirs, llm, job.id)
            await db.flush()
            db.expunge_all()

            stored = await jobs.get_by_id(mine, job.id)
            assert stored is not None
            assert stored.requirements is None
            assert stored.requirements_status == RequirementsStatus.PENDING
            # Nothing was asked of the model either: the scripted answer is
            # still there to be taken, which it would not be had the task read
            # the job and gone on to call.
            unused = await llm.complete(
                prompt="",
                prompt_version=requirements.PROMPT_VERSION,
                expecting=ExtractedRequirements,
            )
            assert unused.content == SAMPLE_REQUIREMENTS

    asyncio.run(check())


class _CorrectingClient:
    """A model slow enough that the HR writes the requirements themselves while
    it is answering, which is the whole race, run deterministically."""

    def __init__(self, db: AsyncSession, scope: Scope, job_id: UUID, *, then_fail: bool) -> None:
        self._db = db
        self._scope = scope
        self._job_id = job_id
        self._then_fail = then_fail

    async def complete[T: BaseModel](
        self,
        *,
        prompt: str,
        data: str | None = None,
        prompt_version: str,
        expecting: type[T],
        reasoning_effort: ReasoningEffort | None = None,
    ) -> Completion[T]:
        await service.correct_requirements(
            self._db, self._scope, "203.0.113.5", self._job_id, HAND_WRITTEN
        )
        if self._then_fail:
            raise LlmError("the model went away while the HR was typing")
        return Completion(
            content=expecting.model_validate(SAMPLE_REQUIREMENTS.model_dump()),
            model_name="fake",
            prompt_version=prompt_version,
        )


def test_a_correction_made_while_the_model_answered_is_not_overwritten() -> None:
    """The HR's list is the one somebody checked. An extraction that started
    before they saved must not land on top of it, the status is the claim, and
    a correction takes it."""

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await _a_job(db, scope)
            llm = _CorrectingClient(db, scope, job.id, then_fail=False)

            await service.extract_requirements(db, scope, llm, job.id)
            await db.flush()
            db.expunge_all()

            stored = await jobs.get_by_id(scope, job.id)
            assert stored is not None
            assert stored.requirements_status == RequirementsStatus.READY
            assert [item["label"] for item in stored.requirements or []] == ["Go"]

    asyncio.run(check())


def test_a_correction_is_not_flagged_failed_by_the_call_it_outran() -> None:
    """The other half: a model that fails after the HR has already answered
    must not leave the job saying nobody could read it."""

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await _a_job(db, scope)
            llm = _CorrectingClient(db, scope, job.id, then_fail=True)

            await service.extract_requirements(db, scope, llm, job.id)
            await db.flush()
            db.expunge_all()

            stored = await jobs.get_by_id(scope, job.id)
            assert stored is not None
            assert stored.requirements_status == RequirementsStatus.READY
            assert [item["label"] for item in stored.requirements or []] == ["Go"]

    asyncio.run(check())


def test_creating_a_job_queues_the_extraction() -> None:
    """And queues it *after* the response, which is the whole point of the
    seam: the session commits when the handler returns, so a task sent any
    earlier can be picked up before the job exists."""

    async def check() -> None:
        async with transaction() as db:
            hr_user_id = await register_hr(db, EMAIL)
            hr_user = await db.get(HrUser, hr_user_id)
            assert hr_user is not None
            hr_user.email_verified_at = datetime.now(UTC)
            scope = Scope(db, hr_user_id)
            after_response = BackgroundTasks()

            job = await service.create(
                db,
                scope,
                TaskQueue(create_broker(TEST_REDIS_URL), after_response),
                "203.0.113.5",
                title="Python Developer",
                description=SAMPLE_JD,
                department="Engineering",
                location="Pune",
                work_mode=WorkMode.HYBRID,
                salary_min=1_800_000,
                salary_max=2_400_000,
                salary_period=SalaryPeriod.YEAR,
                experience=None,
                notice_period=None,
                free_job_allowance=5,
            )

            assert job.requirements_status == RequirementsStatus.PENDING
            queued = _queued(after_response)
            assert queued == [
                (
                    requirements.EXTRACTION_TASK,
                    {"job_id": str(job.id), "hr_user_id": str(hr_user_id)},
                )
            ]

    asyncio.run(check())


def test_a_rewritten_description_is_read_again_and_other_edits_are_not() -> None:
    """The requirements came out of the old wording. An edit to the title did
    not change what the opening asks for, and re-reading on every `PATCH`
    would spend a model call on each one. A form field the requirements
    follow is written into them in code (2026-10-05), still with no call."""

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await _a_job(db, scope)
            job.requirements = requirements.usable(SAMPLE_REQUIREMENTS)
            job.requirements_status = RequirementsStatus.READY
            broker = create_broker(TEST_REDIS_URL)
            redis = await emptied_redis()

            untouched = BackgroundTasks()
            await service.update(
                db,
                scope,
                redis,
                TaskQueue(broker, untouched),
                "203.0.113.5",
                job.id,
                {"title": "Dev"},
            )
            assert _queued(untouched) == []
            assert job.requirements_status == RequirementsStatus.READY

            # The same text again is not a rewrite, and must not cost a call.
            same = BackgroundTasks()
            await service.update(
                db,
                scope,
                redis,
                TaskQueue(broker, same),
                "203.0.113.5",
                job.id,
                {"description": SAMPLE_JD},
            )
            assert _queued(same) == []

            rewritten = BackgroundTasks()
            await service.update(
                db,
                scope,
                redis,
                TaskQueue(broker, rewritten),
                "203.0.113.5",
                job.id,
                {"description": "Senior Go developer, Bengaluru, 8+ years."},
            )
            assert _queued(rewritten) == [
                (
                    requirements.EXTRACTION_TASK,
                    {"job_id": str(job.id), "hr_user_id": str(scope.hr_user_id)},
                )
            ]
            # Pending again, so the screen does not show requirements taken
            # from a description that no longer exists as though they were
            # current.
            assert job.requirements_status == RequirementsStatus.PENDING

            # A form field is written in by code (2026-10-05): no model call.
            job.requirements_status = RequirementsStatus.READY
            job.profile = {"max_notice_days": None}
            notice = BackgroundTasks()
            await service.update(
                db,
                scope,
                redis,
                TaskQueue(broker, notice),
                "203.0.113.5",
                job.id,
                {"notice_period": "30 days", "experience": "5+ years"},
            )
            assert _queued(notice) == []
            assert job.profile["max_notice_days"] == 30
            assert [
                item["minimum_years"] for item in job.requirements if item["kind"] == "EXPERIENCE"
            ] == [5]

    asyncio.run(check())


def test_the_form_goes_into_the_prompt_beside_the_description() -> None:
    """Agreed 2026-10-03: a JD often says no notice period while the form
    does, so the profile is read from both, and a field left empty says so."""
    rendered = requirements.render(
        load_prompt(requirements.PROMPT_NAME, requirements.PROMPT_VERSION).text,
        title="Python Developer",
        description=SAMPLE_JD,
        form=requirements.form_details(
            location="Pune", work_mode="HYBRID", experience=None, notice_period="30 days"
        ),
    )

    assert "Location: Pune\nWork mode: Hybrid\nExperience: not given\nNotice period: 30 days" in (
        rendered
    )
    assert "the form wins" in rendered
    assert requirements.FORM_PLACEHOLDER not in rendered


def test_creating_a_job_really_puts_a_message_on_the_stream() -> None:
    """End to end through the API, because the deferral is the part that can
    silently do nothing: a task added to the wrong place is a task nobody ever
    sends, and no test of the service alone would notice."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await client.post("/jobs", json=A_JOB)
            assert response.status_code == HTTPStatus.CREATED

            redis = create_redis_client(TEST_REDIS_URL)
            try:
                # The response has been received, so the background task has
                # run, `httpx` waits for it the way a server does.
                assert await redis.xlen(STREAM_NAME) == 1
            finally:
                await redis.aclose()

    asyncio.run(check())


def test_the_task_is_sent_only_once_the_job_it_is_about_is_committed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """**The race that left CVs at UPLOADED and jobs at PENDING for good.** A
    worker is fast enough to take a message in the millisecond it is sent, so
    a message sent before the request's transaction commits reaches a worker
    that cannot see its row, finds nothing to do, and acknowledges it. Checked
    from another connection at the moment of sending, which is exactly what
    the worker sees."""
    visible: list[int | None] = []

    async def publish(
        self: TaskQueue, task_name: str, labels: dict[str, str], arguments: dict[str, Any]
    ) -> None:
        engine = create_async_engine(TEST_DATABASE_URL)
        try:
            async with engine.connect() as connection:
                visible.append(
                    await connection.scalar(
                        text("SELECT count(*) FROM jobs WHERE id = :id"),
                        {"id": arguments["job_id"]},
                    )
                )
        finally:
            await engine.dispose()

    monkeypatch.setattr(TaskQueue, "_publish", publish)

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            response = await client.post("/jobs", json=A_JOB)
            assert response.status_code == HTTPStatus.CREATED

    asyncio.run(check())

    assert visible == [1]


def test_the_prompt_the_extractor_asks_for_ships_with_the_release() -> None:
    """A missing prompt file is not a model problem and no retry helps: it is a
    release that cannot do the work it was built for, and this is the cheapest
    place to find out."""
    prompt = load_prompt(requirements.PROMPT_NAME, requirements.PROMPT_VERSION)

    assert requirements.TITLE_PLACEHOLDER in prompt.text
    assert requirements.DESCRIPTION_PLACEHOLDER in prompt.text
    assert prompt.version == requirements.PROMPT_VERSION


def test_the_job_goes_into_the_prompt_and_nothing_is_left_unfilled() -> None:
    """A placeholder still in the text is a prompt asking the model to read a
    description it was never given."""
    rendered = requirements.render(
        load_prompt(requirements.PROMPT_NAME, requirements.PROMPT_VERSION).text,
        title="Python Developer",
        description=SAMPLE_JD,
    )

    assert SAMPLE_JD in rendered
    assert "Python Developer" in rendered
    assert requirements.TITLE_PLACEHOLDER not in rendered
    assert requirements.DESCRIPTION_PLACEHOLDER not in rendered


def test_a_description_full_of_braces_is_still_rendered() -> None:
    """Why this is a replace and not a format: a JD can contain anything, and
    failing on the customer's punctuation would be a screening that never ran."""
    pasted = "Write {handlers} like {this}, and %s templates."

    rendered = requirements.render("{{title}}\n{{description}}", title="Dev", description=pasted)

    assert rendered == f"Dev\n{pasted}"


def test_an_answer_with_nothing_written_on_it_is_dropped() -> None:
    """A valid answer can still hold a blank label, which would be a line in
    the HR's list with no words on it."""
    answered = ExtractedRequirements(
        requirements=[
            Requirement(
                kind=RequirementKind.SKILL,
                label="   ",
                necessity=Necessity.REQUIRED,
                alternatives=[],
                minimum_years=None,
            ),
            *SAMPLE_REQUIREMENTS.requirements,
        ]
    )

    kept = requirements.usable(answered)

    assert len(kept) == len(SAMPLE_REQUIREMENTS.requirements)
    assert all(item["label"].strip() for item in kept)


def test_a_runaway_answer_cannot_fill_the_column() -> None:
    """The model is constrained to the schema, not to a sane number of items."""
    one = SAMPLE_REQUIREMENTS.requirements[0]
    answered = ExtractedRequirements(requirements=[one] * (requirements.MAX_REQUIREMENTS + 10))

    assert len(requirements.usable(answered)) == requirements.MAX_REQUIREMENTS


def test_a_wordy_answer_is_still_readable_back_through_the_api() -> None:
    """A model can write a sentence where a label goes, and the contract the
    requirements are read back with refuses one, so without a bound on the way
    in, every read of that job failed."""
    wordy = Requirement(
        kind=RequirementKind.SKILL,
        label=(
            "Bachelor's degree in Computer Science, Information Technology, "
            "Engineering, Mathematics, Statistics or a related field, with coursework "
            "in databases, distributed systems and algorithms"
        ),
        necessity=Necessity.REQUIRED,
        alternatives=["", "x" * 200, *[f"Tool {n}" for n in range(15)]],
        minimum_years=200,
    )

    stored = requirements.usable(ExtractedRequirements(requirements=[wordy]))
    read_back = RequirementBody.of(stored[0])

    assert read_back.label.startswith("Bachelor's degree in Computer Science")
    assert read_back.label.endswith("…")
    assert len(read_back.alternatives) == requirements.MAX_ALTERNATIVES
    assert read_back.minimum_years is None


def test_a_prompt_that_is_not_in_the_release_is_not_a_model_failure() -> None:
    """`PromptNotFoundError` is deliberately not an `LlmError`: the service
    swallows those and flags the job, and swallowing this one would turn a
    broken deploy into every job quietly ending up FAILED."""
    with pytest.raises(PromptNotFoundError):
        load_prompt(requirements.PROMPT_NAME, "v99")

    assert not issubclass(PromptNotFoundError, LlmError)


def test_a_job_created_with_no_description_waits_for_the_file() -> None:
    """The form offers pasting the text *or* attaching the document, and the
    document is a second request. Queueing the extraction here anyway would
    hand the model an empty description and flag the job FAILED a second
    before the file arrived."""

    async def check() -> None:
        async with transaction() as db:
            hr_user_id = await register_hr(db, EMAIL)
            scope = Scope(db, hr_user_id)
            after_response = BackgroundTasks()

            job = await service.create(
                db,
                scope,
                TaskQueue(create_broker(TEST_REDIS_URL), after_response),
                "203.0.113.5",
                title="Python Developer",
                description="",
                department="Engineering",
                location="Pune",
                work_mode=WorkMode.HYBRID,
                salary_min=1_800_000,
                salary_max=2_400_000,
                salary_period=SalaryPeriod.YEAR,
                experience=None,
                notice_period=None,
                free_job_allowance=5,
            )

            assert job.requirements_status == RequirementsStatus.PENDING
            assert _queued(after_response) == []

    asyncio.run(check())


def test_an_uploaded_file_becomes_the_description_when_there_is_not_one() -> None:
    """What makes "paste the text or attach the document" true rather than a
    sentence over two fields that both turn out to be needed: the requirements
    are read out of `description`, so the file has to end up there."""

    async def check() -> None:
        async with transaction() as db:
            hr_user_id = await register_hr(db, EMAIL)
            scope = Scope(db, hr_user_id)
            after_response = BackgroundTasks()
            job = await _a_job(db, scope, description="")

            await service.attach_jd(
                db,
                scope,
                await emptied_redis(),
                TaskQueue(create_broker(TEST_REDIS_URL), after_response),
                InMemoryObjectStore(),
                "203.0.113.5",
                job.id,
                file_name="jd.docx",
                data=_docx_saying(SAMPLE_JD),
            )

            assert SAMPLE_JD.split("\n")[0] in job.description
            assert job.requirements_status == RequirementsStatus.PENDING
            assert _queued(after_response) == [
                (
                    requirements.EXTRACTION_TASK,
                    {"job_id": str(job.id), "hr_user_id": str(hr_user_id)},
                )
            ]

    asyncio.run(check())


def test_a_pasted_description_is_not_overwritten_by_an_uploaded_file() -> None:
    """Somebody who typed it meant it, and a replacement JD uploaded later must
    not silently rewrite what they wrote."""

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            after_response = BackgroundTasks()
            job = await _a_job(db, scope)
            typed = job.description

            await service.attach_jd(
                db,
                scope,
                await emptied_redis(),
                TaskQueue(create_broker(TEST_REDIS_URL), after_response),
                InMemoryObjectStore(),
                "203.0.113.5",
                job.id,
                file_name="jd.docx",
                data=_docx_saying("something else entirely"),
            )

            assert job.description == typed
            assert _queued(after_response) == []

    asyncio.run(check())


def test_a_file_nothing_can_read_still_attaches() -> None:
    """The upload succeeded, the file is stored and the HR can download it,
    so a document the parser cannot open is a job with no extracted
    requirements, which is a state the screen already shows. Failing the
    request instead would throw away a file that is perfectly fine to keep."""

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            after_response = BackgroundTasks()
            job = await _a_job(db, scope, description="")

            await service.attach_jd(
                db,
                scope,
                await emptied_redis(),
                TaskQueue(create_broker(TEST_REDIS_URL), after_response),
                InMemoryObjectStore(),
                "203.0.113.5",
                job.id,
                file_name="jd.pdf",
                data=b"%PDF-1.7\nnot really a pdf\n%%EOF",
            )

            assert job.jd_file_name == "jd.pdf"
            assert job.description == ""
            assert _queued(after_response) == []

    asyncio.run(check())


def _docx_saying(text: str) -> bytes:
    """A Word document with one paragraph in it, which is all `extract_text`
    needs to find to prove the file reached the parser."""
    buffer = io.BytesIO()
    document = Document()
    document.add_paragraph(text)
    document.save(buffer)
    return buffer.getvalue()


def _queued(after_response: BackgroundTasks) -> list[tuple[str, dict[str, Any]]]:
    """What `TaskQueue` left for the response to send: the task and its
    arguments, with the trace labels left out, those are checked where tracing
    is (`test_task_tracing.py`)."""
    return [
        (cast(str, task.args[0]), cast(dict[str, Any], task.args[2]))
        for task in after_response.tasks
    ]


async def _sign_in(client: AsyncClient, db: AsyncSession) -> None:
    """An HR with a confirmed address, signed in. Committed, because the
    requests run on another connection and would otherwise see no account."""
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()

    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
