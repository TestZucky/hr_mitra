"""Reading the candidate out of a CV's text (T16.1).

The rule this is built on is the one the screening engine is built on: **if you
cannot point at the words, you do not have the value.** A name with no evidence
behind it is a name somebody's autocomplete invented, and it would reach the HR
looking exactly like one that was read off the page. So `usable()` drops it,
and most of what is worth testing here is what it drops.

The three `candidate_*` columns are filled from the same answer rather than
asked for separately, and the answer is the one call a CV gets, the same one
that judges the requirements (`test_cv_matching.py` covers that half). The
duplication into columns is deliberate, those are what a list query sorts on
(T20) and what T22 dials, so what needs a test is that the two cannot
disagree.

The model is the fake throughout. What a real one makes of a real CV is
**T18's** to measure, and no test standing in front of a script can say
anything about it.
"""

import asyncio
from typing import Any
from uuid import uuid4

import pytest

from app.core.llm import FakeLlmClient, LlmClient
from app.core.ownership import Scope
from app.features.applications import repository as applications
from app.features.applications.candidates import (
    MAX_EXPERIENCE_YEARS,
    MAX_SKILLS,
    MAX_VALUE_LENGTH,
    REASONING_EFFORT,
    CvReading,
    Detail,
    Experience,
    ParsedCandidate,
    usable,
)
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.service import screen_cv
from app.features.jobs import repository as jobs
from app.features.jobs.model import JobStatus
from tests.cv_worker import worker_session
from tests.database import prepare_test_database

A_CV = """Priya Sharma
priya.sharma@example.test  +91 (98201) 34-567
Backend Engineer at Flipkart, Pune
Python, PostgreSQL, FastAPI
"""


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def detail(value: str, evidence: str = "as written on the CV") -> Detail:
    return Detail(value=value, evidence=evidence)


def answer(**overrides: Any) -> ParsedCandidate:
    """A complete answer, which is the only kind the model may give, every
    field is nullable and none is optional."""
    fields: dict[str, Any] = {
        "name": detail("Priya Sharma", "Priya Sharma"),
        "email": detail("priya.sharma@example.test"),
        "phone_number": detail("+91 (98201) 34-567"),
        "current_role": detail("Backend Engineer"),
        "location": detail("Pune"),
        "country": detail("IN", "Pune"),
        "total_experience": Experience(years=5.25, evidence="Flipkart, 2019 to 2024"),
        "skills": [detail("Python"), detail("PostgreSQL")],
    }
    return ParsedCandidate(**{**fields, **overrides})


async def an_application(scope: Scope, *, text: str | None = A_CV) -> Application:
    job = await jobs.insert(
        scope,
        title=f"Senior Backend Engineer {uuid4()}",
        description="Python and PostgreSQL.",
        status=JobStatus.OPEN,
    )
    application = await applications.insert(
        scope,
        job_id=job.id,
        cv_file_name="priya.pdf",
        cv_storage_uri=f"cvs/{uuid4()}",
        cv_content_hash=uuid4().hex,
    )
    application.cv_parsed_text = text
    # The state `extract_cv_text` leaves behind: claimed, with the text on it.
    # Setting the text without the claim models a row the pipeline never
    # produces, and `screen_cv` rightly does nothing with one.
    application.status = ApplicationStatus.PROCESSING
    return application


def answering(*candidates: ParsedCandidate) -> LlmClient:
    """The one call's answer: this candidate, and nothing to say about
    requirements, the opening here asks for none."""
    fake = FakeLlmClient()
    fake.script(*(CvReading(candidate=candidate, matches=[]) for candidate in candidates))
    return fake


class TestUsable:
    """What survives a valid answer, and what does not."""

    def test_a_value_keeps_the_words_it_came_from(self) -> None:
        parsed = usable(answer(name=detail("Priya Sharma", "Priya Sharma, Pune")))

        assert parsed["name"] == {"value": "Priya Sharma", "evidence": "Priya Sharma, Pune"}

    def test_a_value_with_no_evidence_is_dropped(self) -> None:
        """**The rule the whole schema exists for.** A name the model produced
        without being able to point at it is a name it invented, and it would
        reach the HR looking exactly like one read off the page."""
        parsed = usable(answer(name=Detail(value="Priya Sharma", evidence="   ")))

        assert parsed["name"] is None

    def test_evidence_with_no_value_is_dropped_too(self) -> None:
        parsed = usable(answer(email=Detail(value="", evidence="somewhere on the CV")))

        assert parsed["email"] is None

    def test_a_field_the_cv_does_not_give_stays_missing(self) -> None:
        """Null is a real answer: "the CV does not say" is different from "the
        CV says nothing useful", and only the first is worth storing as a gap."""
        parsed = usable(answer(location=None, total_experience=None))

        assert parsed["location"] is None
        assert parsed["total_experience"] is None

    def test_the_country_is_kept_as_a_code(self) -> None:
        parsed = usable(answer(country=detail("us", "Austin, Texas")))

        assert parsed["country"] == {"value": "US", "evidence": "Austin, Texas"}

    def test_a_country_that_is_not_a_code_is_dropped(self) -> None:
        """A name, or a code nobody has, would never equal an opening's
        country, and the candidate would read as living abroad."""
        assert usable(answer(country=detail("India", "Pune")))["country"] is None
        assert usable(answer(country=detail("XX", "Pune")))["country"] is None

    def test_experience_arrives_as_a_number_for_the_rule_layer(self) -> None:
        """T17.1 compares this against a requirement's `minimum_years`. A rule
        layer that had to parse "5 years 3 months" out of a string would be
        doing the model's job again, worse."""
        parsed = usable(answer())

        assert parsed["total_experience"] == {
            "years": 5.25,
            "evidence": "Flipkart, 2019 to 2024",
        }

    def test_an_impossible_amount_of_experience_is_dropped(self) -> None:
        """Arithmetic gone wrong, a graduation year read as a start date,
        rather than a candidate. Dropped, so the rule layer compares against
        nothing instead of against a number that cannot be true."""
        parsed = usable(
            answer(total_experience=Experience(years=MAX_EXPERIENCE_YEARS + 1, evidence="1962"))
        )

        assert parsed["total_experience"] is None

    def test_negative_experience_is_dropped(self) -> None:
        parsed = usable(answer(total_experience=Experience(years=-2, evidence="?")))

        assert parsed["total_experience"] is None

    def test_the_skills_list_is_bounded(self) -> None:
        """A model that keeps going has stopped answering the question, and
        this column is read whole by everything downstream."""
        parsed = usable(answer(skills=[detail(f"skill {n}") for n in range(MAX_SKILLS + 20)]))

        assert len(parsed["skills"]) == MAX_SKILLS

    def test_a_skill_with_no_evidence_does_not_take_the_list_with_it(self) -> None:
        parsed = usable(
            answer(skills=[detail("Python"), Detail(value="Rust", evidence=""), detail("SQL")])
        )

        assert [skill["value"] for skill in parsed["skills"]] == ["Python", "SQL"]

    def test_a_field_holding_a_paragraph_is_cut_to_a_field(self) -> None:
        parsed = usable(answer(current_role=detail("Engineer " * 200)))

        assert parsed["current_role"] is not None
        assert len(parsed["current_role"]["value"]) == MAX_VALUE_LENGTH


class TestReadingTheCandidate:
    def test_the_candidate_lands_on_the_row_with_its_evidence(self) -> None:
        async def check() -> None:
            async with worker_session() as (db, mine, _):
                application = await an_application(mine)

                await screen_cv(db, mine, answering(answer()), application.id)

                assert application.cv_parsed_data is not None
                assert application.cv_parsed_data["name"]["value"] == "Priya Sharma"
                assert application.cv_parsed_data["skills"][0]["value"] == "Python"

        asyncio.run(check())

    def test_the_cv_is_read_in_one_call_with_a_little_reasoning(self) -> None:
        """**One call per CV**, and at low effort: the provider's default spent
        over a minute thinking about a CV, and none at all counted a career
        break as work. The CV goes as its own message (T16.2)."""
        fake = FakeLlmClient()
        fake.script(CvReading(candidate=answer(), matches=[]))

        async def check() -> None:
            async with worker_session() as (db, mine, _):
                application = await an_application(mine)

                await screen_cv(db, mine, fake, application.id)

        asyncio.run(check())

        assert len(fake.asked) == 1
        assert fake.asked[0].reasoning_effort == REASONING_EFFORT == "low"
        assert fake.asked[0].data == A_CV

    def test_the_three_columns_are_filled_from_the_same_answer(self) -> None:
        """They are a copy of what is in `cv_parsed_data`, because a list query
        sorts on them (T20) and T22 dials one. What must never happen is the
        two disagreeing."""

        async def check() -> None:
            async with worker_session() as (db, mine, _):
                application = await an_application(mine)

                await screen_cv(db, mine, answering(answer()), application.id)

                assert application.cv_parsed_data is not None
                assert application.candidate_name == "Priya Sharma"
                assert application.candidate_email == "priya.sharma@example.test"
                assert application.candidate_name == application.cv_parsed_data["name"]["value"]

        asyncio.run(check())

    def test_a_phone_number_loses_the_formatting_a_person_typed(self) -> None:
        """Two CVs writing the same number differently must store the same
        string. **Not full E.164**, a number without a country code cannot be
        made into one without guessing the country, and guessing wrong dials a
        stranger (T22)."""

        async def check() -> None:
            async with worker_session() as (db, mine, _):
                application = await an_application(mine)

                await screen_cv(db, mine, answering(answer()), application.id)

                assert application.candidate_phone_number == "+919820134567"

        asyncio.run(check())

    def test_a_number_written_with_a_dialling_prefix_becomes_a_plus(self) -> None:
        async def check() -> None:
            async with worker_session() as (db, mine, _):
                application = await an_application(mine)
                scripted = answer(phone_number=detail("0091 98201 34567"))

                await screen_cv(db, mine, answering(scripted), application.id)

                assert application.candidate_phone_number == "+919820134567"

        asyncio.run(check())

    def test_a_column_stays_empty_when_the_cv_did_not_say(self) -> None:
        """Null means "not found in the CV", which is what the candidate table
        already shows as an em dash (T14.4)."""

        async def check() -> None:
            async with worker_session() as (db, mine, _):
                application = await an_application(mine)
                scripted = answer(email=None, phone_number=None)

                await screen_cv(db, mine, answering(scripted), application.id)

                assert application.candidate_name == "Priya Sharma"
                assert application.candidate_email is None
                assert application.candidate_phone_number is None

        asyncio.run(check())

    def test_a_cv_that_is_already_decided_is_not_parsed_again(self) -> None:
        """A redelivered task (T11.2a) arrives at a row that already has text
        *and* a decision. Reading it again would pay for a model call to
        overwrite what is there."""
        fake = FakeLlmClient()

        async def check() -> None:
            async with worker_session() as (db, mine, _):
                application = await an_application(mine)
                application.status = ApplicationStatus.SCREENED

                await screen_cv(db, mine, fake, application.id)

                assert fake.asked == []
                assert application.cv_parsed_data is None

        asyncio.run(check())

    def test_a_cv_with_no_text_is_not_asked_about(self) -> None:
        """`extract_cv_text` already sent it to a person as a REVIEW (T15.2).
        Asking a model about an empty string is a bill for an answer nobody can
        use."""
        fake = FakeLlmClient()

        async def check() -> None:
            async with worker_session() as (db, mine, _):
                application = await an_application(mine, text=None)

                await screen_cv(db, mine, fake, application.id)

                assert application.cv_parsed_data is None

        asyncio.run(check())

    def test_a_model_that_cannot_answer_leaves_the_candidate_unread(self) -> None:
        """Not re-raised, so the queue does not retry: the SDK has already
        retried what was worth retrying inside that call (T12.2). A candidate
        the model could not read is a thinner screening, not a failed one, and
        thin evidence is exactly what REVIEW is for."""

        async def check() -> None:
            async with worker_session() as (db, mine, _):
                application = await an_application(mine)

                # Nothing scripted, so the fake refuses rather than inventing.
                await screen_cv(db, mine, FakeLlmClient(), application.id)

                assert application.cv_parsed_data is None
                assert application.candidate_name is None

        asyncio.run(check())

    def test_another_hrs_application_cannot_be_reached(self) -> None:
        async def check() -> None:
            async with worker_session() as (db, mine, theirs):
                application = await an_application(mine)

                await screen_cv(db, theirs, answering(answer()), application.id)

                assert application.cv_parsed_data is None

        asyncio.run(check())
