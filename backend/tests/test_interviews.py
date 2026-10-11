"""The candidate's spoken interview (D21), from the link to the result.

What is worth protecting: **the link** (sent once, hashed, used up only by a
completed call, replaced by a resend); **the call's setup** (our questions and
our instructions, minted server-side); **the score** (made from the candidate's
own recording, never from text the browser sends, and decided by code); and
**what it does to the candidate** (a clear pass shortlisted, a
clear fail rejected, anything else left for the HR, emailed every time).
"""

import asyncio
import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from taskiq import TaskiqMessage, TaskiqResult

from app.core.config import Settings
from app.core.documents import PDF_TYPE
from app.core.llm import FakeLlmClient, load_prompt
from app.core.ownership import Scope
from app.core.queue import MAX_ATTEMPTS, STREAM_NAME, create_broker
from app.core.storage import InMemoryObjectStore
from app.core.voice import FakeVoiceClient, Segment
from app.features.applications import questions
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.questions import InterviewQuestions
from app.features.audit_logs.model import AuditLog
from app.features.hr_users.model import HrUser
from app.features.interviews import assessment, listener, script, service, tasks
from app.features.interviews.assessment import Assessment, MarkedAnswer
from app.features.interviews.hearing import ENDED, candidate_lines, ended_because
from app.features.interviews.listener import CallListeners
from app.features.interviews.live_call import GOODBYE_SECONDS, LiveCall
from app.features.interviews.model import HeardState, Interview, InterviewResult, InterviewStatus
from app.features.interviews.names import INTERVIEW_LABEL, SCORE_TASK
from app.features.jobs.model import Job
from tests.database import (
    PHRASE,
    TEST_DATABASE_URL,
    TEST_REDIS_URL,
    Inbox,
    committing_api,
    emptied_redis,
    post_open_job,
    prepare_test_database,
    register_hr,
)

EMAIL = "asha@northwind.test"
A_JOB: dict[str, Any] = {
    "title": "Content Writer",
    "description": "Long-form writing for a B2B audience.",
    "department": "Marketing",
    "location": "Mumbai",
    "workMode": "HYBRID",
    "salaryPeriod": "YEAR",
    "salaryMin": 600000,
    "salaryMax": 1000000,
    "maxHikePercent": 30,
}
WEBM = "audio/webm"


def _settings() -> Settings:
    return Settings(database_url=TEST_DATABASE_URL, redis_url=TEST_REDIS_URL)


# --- The rules, without a database -------------------------------------------


def test_the_questions_follow_the_agreed_conversation() -> None:
    """Agreed 2026-10-02: their role, their recent project, three must-have
    skill questions and a scenario from the JD and CV, why they want a
    change, notice period, and salary last. No location question: location is
    a flag from the CV."""
    asked = script.questions_for(
        job_title="Content Writer",
        company="Tijori Cloud",
        technical=["Q one?", "Q two?", "Q three?", "Q four?", "Q five?"],
    )

    # Every question but the one on where they can work, asked only of some.
    assert len(asked) == script.MAX_QUESTIONS - 1
    assert asked[0] == script.ROLE_QUESTION
    assert asked[1] == script.RECENT_PROJECT_QUESTION
    assert asked[2:6] == ["Q one?", "Q two?", "Q three?", "Q four?"]
    assert asked[6].startswith(script.INTEREST_START) and "Tijori Cloud" in asked[6]
    assert asked[7] == script.NOTICE_QUESTION
    assert asked[-1] == script.SALARY_QUESTION
    assert not any("relocating" in question for question in asked)


@pytest.mark.parametrize(
    ("abroad", "remote", "needs_work_rights", "asks"),
    [
        (True, False, False, ["relocate"]),
        (True, False, True, ["relocate", "need a visa"]),
        (True, True, True, ["need a visa"]),
        # A CV that does not say is asked only when the role needs the right.
        (None, False, True, ["relocate", "need a visa"]),
        (None, False, False, None),
        # Remote with no right needed, or a candidate already there: nothing.
        (True, True, False, None),
        (False, False, True, None),
    ],
)
def test_where_they_live_and_may_work_is_asked_only_when_it_is_a_question(
    abroad: bool | None, remote: bool, needs_work_rights: bool, asks: list[str] | None
) -> None:
    """Agreed 2026-10-11: a candidate from another country is asked whether
    they would relocate and, when the role needs it, whether they may work
    there. Never their nationality. Worth no points, after notice period."""
    where = script.where_question(
        country_name="the United States",
        place="New York, United States",
        remote=remote,
        abroad=abroad,
        needs_work_rights=needs_work_rights,
    )

    if asks is None:
        assert where is None
        return
    assert where is not None and script.asks_where(where)
    assert all(words in where for words in asks)
    asked = script.questions_for(
        job_title="Chef", company=None, technical=["A?", "B?", "C?", "D?"], where=where
    )
    assert len(asked) == script.MAX_QUESTIONS
    assert asked[-3:] == [script.NOTICE_QUESTION, where, script.SALARY_QUESTION]
    assert script.question_weights(asked)[-2] == 0
    assert sum(script.question_weights(asked)) == 100


def test_each_question_carries_its_points_as_the_product_owner_set_them() -> None:
    asked = script.questions_for(
        job_title="Content Writer", company=None, technical=["A?", "B?", "C?", "D?"]
    )

    weights = script.question_weights(asked)

    # Role, project, three must-haves, the scenario, why switch, notice, CTC.
    assert weights == [15, 15, 15, 15, 10, 15, 5, 5, 5]
    assert sum(weights) == 100
    assert "Content Writer" in asked[6]


@pytest.mark.parametrize(
    ("work_mode", "location", "said", "unsaid"),
    [
        ("HYBRID", "Pune, India", ["hybrid", "Pune, India"], ["fully"]),
        ("ONSITE", "Pune, India", ["in the office", "Pune, India"], ["hybrid"]),
        ("REMOTE", "Remote", ["fully remote"], ["office"]),
        (None, "Remote", ["fully remote"], ["office"]),
        (None, "Pune, India", ["based in Pune, India"], ["fully"]),
    ],
)
def test_maya_may_say_what_the_hr_put_on_the_opening(
    work_mode: str | None, location: str, said: list[str], unsaid: list[str]
) -> None:
    """What a candidate most often asks about the role, from the opening's
    form, never guessed: where, how much experience, and the notice period
    accepted (agreed 2026-10-03)."""
    facts = script.role_facts(
        job_title="Flask Developer",
        work_mode=work_mode,
        job_location=location,
        experience="3-5 years",
        notice_period="30 days",
    )
    assert "Experience asked for: 3-5 years." in facts
    assert "Notice period accepted: 30 days." in facts

    assert "Flask Developer" in facts
    assert all(phrase in facts for phrase in said)
    assert not any(phrase in facts for phrase in unsaid)


def test_the_brief_is_the_whole_call_in_an_indian_hr_recruiters_voice() -> None:
    """One prompt runs the call (2026-10-03): who she is, how an Indian HR
    recruiter speaks, every question in order, and the rules."""
    brief = script.instructions(
        first_name="Rahul",
        job_title="Content Writer",
        company="Tijori Cloud",
        max_minutes=10,
        questions=[script.ROLE_QUESTION, script.NOTICE_QUESTION, script.SALARY_QUESTION],
        facts="The role is Content Writer. It is fully remote.",
        description="Write buyer guides.",
        max_hike_percent=None,
        country="IN",
    )

    assert '"Hi Rahul, this is Maya from Tijori Cloud."' in brief
    assert "AI assistant" in brief and "recorded" in brief
    assert "Indian English" in brief and "Write buyer guides." in brief
    assert brief.index(script.ROLE_QUESTION) < brief.index(script.SALARY_QUESTION)
    assert "Ask every question below, in order" in brief
    assert "never negotiate" in brief and "%" not in brief
    assert script.CLOSING in brief
    # What the job description does not answer, she says so: she cannot look
    # anything up (2026-10-04).
    assert script.NOT_HERS_TO_ANSWER in brief and "never\n  say you are checking" in brief


def test_the_hike_is_said_only_when_the_hr_put_one_on_the_opening() -> None:
    def brief(hike: int | None) -> str:
        return script.instructions(
            first_name=None,
            job_title="Dev",
            company=None,
            max_minutes=10,
            questions=[script.SALARY_QUESTION],
            facts="The role is Dev.",
            description="",
            max_hike_percent=hike,
            country="IN",
        )

    assert "up to 25% over their current salary" in brief(25)
    assert "the hiring team will discuss it with them" in brief(None)


def test_her_voice_follows_the_openings_country_and_pay_never_reaches_her() -> None:
    assert script.voice_for("IN").voice == "gleam"
    # Every other country speaks plain international English (2026-10-07).
    assert script.voice_for("AE") == script.INTERNATIONAL
    assert "Indian" not in script.voice_for("US").manner
    description = (
        "Python Developer\nCompensation: ₹25-30 LPA\nBuild REST APIs.\n"
        "Salary depends on experience.\nHybrid, in Pune.\nAED 8,000 a month."
    )
    assert script.without_pay(description) == "Python Developer\nBuild REST APIs.\nHybrid, in Pune."


def test_the_technical_questions_are_found_in_any_link_ever_made() -> None:
    """Read from the frozen list, so a link made before 2026-10-02 (company
    question, technical, notice) and a new one (technical, then the interest
    question) are both probed."""
    asked = script.questions_for(
        job_title="Flask Developer",
        company="Tijori Cloud",
        technical=["How did you structure your Flask app?", "How did you test it?"],
    )
    assert script.technical_of(asked) == [
        "How did you structure your Flask app?",
        "How did you test it?",
    ]
    older = [
        script.ROLE_QUESTION,
        "What do you know about Tijori Cloud, and why would you like to join?",
        "How did you deploy it?",
        script.NOTICE_QUESTION,
        script.SALARY_QUESTION,
    ]
    assert script.technical_of(older) == ["How did you deploy it?"]
    assert script.technical_positions(["Before notice periods were a question?"]) == []


def test_the_interview_prompt_ships_and_nothing_is_left_unfilled() -> None:
    prompt = load_prompt(questions.INTERVIEW_PROMPT_NAME, questions.INTERVIEW_PROMPT_VERSION)

    rendered = questions.render(
        prompt.text,
        title="Flask Developer",
        description="Flask and PostgreSQL.",
        requirements=[{"kind": "SKILL", "label": "Flask", "necessity": "REQUIRED"}],
        unsettled=["Celery"],
        count=4,
        responsibilities=["Build REST APIs"],
    )

    assert "{{" not in rendered
    assert "Responsibilities: Build REST APIs" in rendered
    assert "exactly 4 questions" in rendered
    assert "Left open by the screening: Celery" in rendered


def test_salary_is_asked_and_noted_and_the_hike_worked_out_for_the_hr() -> None:
    """Agreed 2026-10-01: live negotiation went wrong, so the call only asks;
    the hike against the opening's cap is worked out after it."""

    def marked(current: float | None, expected: float | None) -> Assessment:
        return Assessment(
            answers=[], summary="", current_salary_yearly=current, expected_salary_yearly=expected
        )

    lakh = 100_000
    assert assessment.salary_line(marked(20 * lakh, 26 * lakh), 30) == (
        "Salary: 20 LPA now, expects 26 LPA, a 30% hike, within this opening's 30% cap."
    )
    assert assessment.salary_line(marked(20 * lakh, 32 * lakh), 30) == (
        "Salary: 20 LPA now, expects 32 LPA, a 60% hike, above this opening's 30% cap."
    )
    assert assessment.salary_line(marked(12 * lakh, 15 * lakh), None) == (
        "Salary: 12 LPA now, expects 15 LPA, a 25% hike."
    )
    assert assessment.salary_line(marked(None, 18 * lakh), 30) == (
        "Salary: expects 18 LPA; the other figure was not given."
    )
    assert assessment.salary_line(marked(None, None), 30) is None
    # A cook paid by the month reads hers by the month (2026-10-05).
    assert assessment.salary_line(marked(264_000, 312_000), 20, "MONTH") == (
        "Salary: ₹22,000 a month now, expects ₹26,000 a month, a 18% hike,"
        " within this opening's 20% cap."
    )
    # A role abroad reads in its own currency (2026-10-07).
    assert assessment.salary_line(marked(84_000, 96_000), None, "MONTH", "AED") == (
        "Salary: AED 7,000 a month now, expects AED 8,000 a month, a 14% hike."
    )
    assert script.CLOSING.endswith("Do you have any questions for the team?")


def test_a_salary_said_in_another_currency_stays_in_it() -> None:
    """2026-10-11: an Indian candidate's lakhs on a role in dollars are
    rupees, never converted; two currencies have no hike between them."""

    def marked(current: str | None, expected: str | None) -> Assessment:
        return Assessment(
            answers=[],
            summary="",
            current_salary_yearly=1_200_000,
            current_salary_currency=current,
            expected_salary_yearly=1_800_000 if expected == "INR" else 120_000,
            expected_salary_currency=expected,
        )

    assert assessment.salary_line(marked("INR", "USD"), 30, "YEAR", "USD") == (
        "Salary: 12 LPA now, expects USD 120,000 a year."
    )
    assert assessment.salary_line(marked("inr", "INR"), 30, "YEAR", "USD") == (
        "Salary: 12 LPA now, expects 18 LPA, a 50% hike, above this opening's 30% cap."
    )
    # No currency, or not a code: the opening's.
    assert assessment.salary_line(marked(None, "dollars"), None, "YEAR", "USD") == (
        "Salary: USD 1,200,000 a year now, expects USD 120,000 a year, a -90% hike."
    )


def test_what_the_call_heard_on_where_they_can_work_is_noted_for_the_hr() -> None:
    """Not eligible only when the role needs the right, does not sponsor, and
    the candidate needs a visa; anything else is a fact for the HR."""

    def notes(
        relocation: str | None, rights: str | None, *, needs: bool = True, sponsors: bool = False
    ) -> tuple[list[str], list[str]]:
        marked = Assessment(
            answers=[],
            summary="",
            relocation=relocation,  # type: ignore[arg-type]
            work_rights=rights,  # type: ignore[arg-type]
        )
        return assessment.where_notes(
            marked,
            country_name="the United States",
            place="New York, United States",
            needs_work_rights=needs,
            sponsors_visa=sponsors,
        )

    assert notes("WILL_RELOCATE", "NEEDS_VISA") == (
        [
            "Not eligible: would need a visa to work in the United States, "
            "and this opening does not sponsor one."
        ],
        ["Location: would relocate to New York, United States."],
    )
    assert notes("LIVES_THERE", "ALLOWED") == (
        [],
        [
            "Location: lives in New York, United States.",
            "Work rights: allowed to work in the United States.",
        ],
    )
    assert notes(None, "NEEDS_VISA", sponsors=True) == (
        [],
        ["Work rights: would need a visa to work in the United States, which you sponsor."],
    )
    assert notes("WILL_NOT_RELOCATE", None, needs=False) == (
        ["Location: would not relocate to New York, United States."],
        [],
    )


SAID = "I write buyer guides for finance teams."


def _heard(asked: int) -> list[assessment.Heard]:
    return [assessment.Heard(f"Q{number}?", SAID, 0, 1000) for number in range(asked)]


def _marks(*scores: int | None, quote: str | None = "buyer guides") -> Assessment:
    """`None` is a question the candidate did not answer. Every mark quotes
    `quote`, which is something the candidate said unless a test says not."""
    return Assessment(
        answers=[
            MarkedAnswer(
                number=number,
                answered=score is not None,
                score=score or 0,
                reason="because",
                quote=quote,
            )
            for number, score in enumerate(scores, start=1)
        ],
        summary="A summary.",
    )


@pytest.mark.parametrize(
    ("scores", "expected"),
    [
        ((8, 7, 9, 7), InterviewResult.PASS),
        # Every answer good but one question left unanswered: not a clear pass.
        ((9, 9, 9, None), InterviewResult.UNSURE),
        ((6, 5, 6, 5), InterviewResult.UNSURE),
        ((3, 4, 3, 2), InterviewResult.FAIL),
        # Half the questions unanswered is a fail, whatever the rest scored.
        ((9, None, None, None), InterviewResult.FAIL),
    ],
)
def test_code_decides_from_the_marks(
    scores: tuple[int | None, ...], expected: InterviewResult
) -> None:
    assert assessment.result_of(_marks(*scores), _heard(len(scores))) == expected


@pytest.mark.parametrize(
    ("bar", "pass_average", "fail_average"),
    [
        (40, 6.0, 3.0),
        (50, 6.5, 3.5),
        (60, 7.0, 4.0),
        (70, 7.5, 4.5),
        (80, 8.0, 5.0),
        (100, 9.0, 6.0),
    ],
)
def test_the_opening_bar_sets_how_strictly_a_call_is_marked(
    bar: int, pass_average: float, fail_average: float
) -> None:
    """Agreed 2026-10-01: strict at 80%, a bit relaxed at 50%, and the default
    60% bar exactly what every call was marked against before."""
    assert assessment.cutoffs(bar) == assessment.Cutoffs(pass_average, fail_average)


def test_the_same_call_passes_a_relaxed_bar_and_is_left_to_the_hr_at_a_strict_one() -> None:
    marks, heard = _marks(7, 7, 7, 7), _heard(4)

    assert assessment.result_of(marks, heard, bar=assessment.cutoffs(50)) == InterviewResult.PASS
    assert assessment.result_of(marks, heard, bar=assessment.cutoffs(80)) == InterviewResult.UNSURE
    # A 4.5 average: the HR's call at the default bar, rejected at 80%.
    low = _marks(5, 4, 5, 4)
    assert assessment.result_of(low, heard) == InterviewResult.UNSURE
    assert assessment.result_of(low, heard, bar=assessment.cutoffs(80)) == InterviewResult.FAIL


@pytest.mark.parametrize(
    ("scores", "expected"),
    [
        # Three of seven asked before time ran out, all answered well: the four
        # never asked are not the candidate's failure, nor a pass either.
        ((9, 8, 9, None, None, None, None), InterviewResult.UNSURE),
        # What was asked was answered badly: a fail on those alone.
        ((2, 3, 1, None, None, None, None), InterviewResult.FAIL),
        # Asked and left unanswered still counts against them.
        ((9, None, None, None, None, None, None), InterviewResult.FAIL),
    ],
)
def test_questions_the_call_never_reached_do_not_count(
    scores: tuple[int | None, ...], expected: InterviewResult
) -> None:
    assert assessment.result_of(_marks(*scores), _heard(len(scores)), reached=3) == expected


def test_how_far_the_call_got_is_the_further_of_the_marks_and_the_speech() -> None:
    heard = [{"question": None, "text": "Hello"}, {"question": 2, "text": "Yes"}]

    assert assessment.questions_reached(heard, [100, 9000]) == 3
    assert assessment.questions_reached(heard, [100, 9000, 20000, 41000]) == 4
    assert assessment.questions_reached(None, None) == 0


def test_an_answer_counts_only_if_it_rests_on_what_the_candidate_said() -> None:
    """The model's word alone is not enough: over silence, or with a quote of
    words never said and no answer of their own, a mark counts for nothing."""
    silent = [assessment.Heard(f"Q{number}?", "", 0, 1000) for number in range(3)]
    assert assessment.result_of(_marks(10, 10, 10, quote=None), silent) == InterviewResult.FAIL
    assert (
        assessment.result_of(_marks(10, 10, 10, quote="ten years of Go"), silent)
        == InterviewResult.FAIL
    )


def test_a_real_answer_counts_without_a_quote() -> None:
    """A pre-screen, not an exam (2026-10-03): a short factual answer is often
    not quoted, and the candidate did answer."""
    assert assessment.result_of(_marks(10, 10, 10, quote=None), _heard(3)) == InterviewResult.PASS


def test_a_quote_counts_through_a_transcription_slip() -> None:
    """The case that failed a real candidate: the call heard "a minority
    period", the model quoted "notice period". Case, punctuation and most of
    the words are enough."""
    heard = [
        assessment.Heard("Notice period?", "So, a minority period is around thirty days.", 0, 1)
    ]
    mark = MarkedAnswer(
        number=1, answered=True, score=10, reason="Clear.", quote="Notice period is around 30 days"
    )
    tidy = mark.model_copy(update={"quote": "notice period is around thirty days"})

    assert assessment.stored(Assessment(answers=[tidy], summary="."), heard)[0]["quote"]
    assert assessment._quoted(tidy, heard[0].answer)
    assert not assessment._quoted(
        mark.model_copy(update={"quote": "I led a team of forty"}), heard[0].answer
    )


def test_what_the_call_heard_is_placed_under_its_questions() -> None:
    """Speech before the first question (the greeting) is nobody's answer;
    everything after a question is under it, together."""
    heard = assessment.from_the_call(
        [
            {"question": None, "text": "Yes, now is fine.", "startMs": 500},
            {"question": 0, "text": "I write guides.", "startMs": 4000, "endMs": 6000},
            {"question": 0, "text": "Mostly for fintechs.", "startMs": 7000, "endMs": 9000},
            {"question": 7, "text": "Out of range.", "startMs": 9500},
        ],
        ["What do you do?", "Notice period?"],
    )

    assert [item.answer for item in heard] == ["I write guides. Mostly for fintechs.", ""]
    assert (heard[0].start_ms, heard[0].end_ms) == (4000, 9000)


def test_speech_goes_under_the_question_asked_before_it() -> None:
    """The greeting before the first question is nobody's answer."""
    heard = assessment.split_by_question(
        [(0.5, 1.5, "Yes I'm ready."), (4.0, 9.0, "I write guides."), (21.0, 25.0, "Thirty days.")],
        [3000, 20000],
        ["What do you do?", "Notice period?"],
    )

    assert [item.answer for item in heard] == ["I write guides.", "Thirty days."]
    assert (heard[0].start_ms, heard[0].end_ms) == (4000, 9000)


def test_a_quote_the_candidate_never_said_is_dropped() -> None:
    """A reason must rest on words that are in the answer."""
    heard = [assessment.Heard("Q?", "I have run a newsletter for two years.", 0, 1000)]
    marked = Assessment(
        answers=[
            MarkedAnswer(
                number=1, answered=True, score=8, reason="r", quote="I won an award for it"
            )
        ],
        summary="s",
    )

    assert assessment.stored(marked, heard)[0]["quote"] is None


# --- The whole thing, against the database ------------------------------------


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    prepare_test_database()


async def _in_telephonic_round(client: AsyncClient, db: AsyncSession) -> tuple[UUID, UUID]:
    """A signed-in HR with one candidate in the telephonic round."""
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    hr_user.company_name = "Tijori Cloud"
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT

    job_id = (await post_open_job(client, A_JOB)).json()["id"]
    uploaded = await client.post(
        f"/jobs/{job_id}/applications",
        files=[("files", ("priya.pdf", b"%PDF-1.7 a CV\n%%EOF", PDF_TYPE))],
    )
    application_id = UUID(uploaded.json()["accepted"][0]["applicationId"])
    db.expire_all()
    application = await db.get(Application, application_id)
    assert application is not None
    application.candidate_name = "Priya Sharma"
    application.candidate_email = "priya@example.test"
    application.status = ApplicationStatus.TELEPHONIC_ROUND
    application.prescreen_questions = [{"category": "TECHNICAL", "text": "Tell me about SEO."}]
    await db.commit()
    return hr_user_id, application_id


def _token(inbox: Inbox) -> str:
    return inbox.interview_links[-1].rsplit("/", 1)[-1]


async def _invite(
    db: AsyncSession,
    hr_user_id: UUID,
    application_id: UUID,
    inbox: Inbox,
    llm: FakeLlmClient | None = None,
) -> None:
    """A link, with the model down unless one is given: the call then asks
    the technical questions written for the HR."""
    await service.invite_if_due(
        db, Scope(db, hr_user_id), inbox, llm or FakeLlmClient(), _settings(), application_id
    )
    await db.commit()


def _recording(marks: list[int]) -> dict[str, Any]:
    return {
        "files": [
            ("call", ("call.webm", b"both voices", WEBM)),
            ("microphone", ("microphone.webm", b"the candidate", WEBM)),
        ],
        "data": {"question_marks": json.dumps(marks)},
    }


def test_a_candidate_living_abroad_is_asked_where_they_can_work() -> None:
    """The CV says Texas, the opening is in India and needs the right to work
    there (2026-10-11): the link asks, before salary."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            application = await db.get(Application, application_id)
            job = await db.get(Job, await _job_of(db, application_id))
            assert application is not None and job is not None
            application.cv_parsed_data = {"country": {"value": "US", "evidence": "Austin, TX"}}
            job.needs_work_rights = True
            await db.commit()

            await _invite(db, hr_user_id, application_id, inbox)

            interview = (await db.scalars(select(Interview))).one()
            where = interview.questions[-2]
            assert script.asks_where(where)
            assert "allowed to work in India" in where
            assert interview.questions[-1] == script.SALARY_QUESTION

    asyncio.run(check())


def test_a_candidate_in_the_round_is_sent_one_link_stored_only_as_a_hash() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            inbox = Inbox()

            await _invite(db, hr_user_id, application_id, inbox)
            # Asked twice, the worker after a screening, and a redelivery,
            # sends once.
            await _invite(db, hr_user_id, application_id, inbox)

            assert len(inbox.interview_links) == 1
            assert "/interview/" in inbox.interview_links[0]
            interview = (await db.scalars(select(Interview))).one()
            assert _token(inbox) not in interview.token_hash
            assert interview.email_sent_at is not None
            assert interview.expires_at > datetime.now(UTC) + timedelta(days=9)
            assert "Tell me about SEO." in interview.questions

    asyncio.run(check())


CV = "Priya Sharma\nContent writer at Zomato, 2020 to 2024. SEO briefs and buyer guides."
WRITTEN = InterviewQuestions(
    questions=[
        "  How did you research keywords for the buyer guides at Zomato?  ",
        "",
        "How did you measure whether an SEO brief worked?",
        "How did you choose which guides to update first?",
        "How did you work with the product team on a launch page?",
        "A fifth one, past what the call asks.",
    ]
)
ASKED = [
    "How did you research keywords for the buyer guides at Zomato?",
    "How did you measure whether an SEO brief worked?",
    "How did you choose which guides to update first?",
    "How did you work with the product team on a launch page?",
]


async def _with_cv(db: AsyncSession, application_id: UUID) -> None:
    application = await db.get(Application, application_id)
    assert application is not None
    application.cv_parsed_text = CV
    await db.commit()


def test_the_link_asks_technical_questions_written_from_the_jd_and_cv() -> None:
    """Written when the link is made, whether or not the HR ever pressed the
    button: the CV goes as data, and the answer is trimmed to the call."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _with_cv(db, application_id)
            llm = FakeLlmClient()
            llm.script(WRITTEN)

            await _invite(db, hr_user_id, application_id, Inbox(), llm)

            interview = (await db.scalars(select(Interview))).one()
            assert script.technical_of(interview.questions) == ASKED
            assert "Tell me about SEO." not in interview.questions
            assert llm.asked[0].data == CV
            assert CV not in llm.asked[0].prompt
            assert llm.asked[0].prompt_version == questions.INTERVIEW_PROMPT_VERSION

    asyncio.run(check())


FRESH = InterviewQuestions(
    questions=[
        "How did you plan the content calendar at Zomato?",
        "How did you brief freelance writers on a guide?",
        "How did you decide a guide was ready to publish?",
        "How did you handle feedback from the legal team?",
    ]
)


def test_a_restart_after_a_call_asks_new_technical_questions() -> None:
    """A candidate who heard the questions and hung up must not come back to
    the same ones (2026-10-01). The new ones are written to avoid every one
    asked before; the questions that are not technical stay."""

    async def check() -> None:
        llm = FakeLlmClient()
        async with committing_api(llm=llm, voice=FakeVoiceClient()) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _with_cv(db, application_id)
            inbox = Inbox()
            written = FakeLlmClient()
            written.script(WRITTEN)
            await _invite(db, hr_user_id, application_id, inbox, written)
            token = _token(inbox)
            interview = (await db.scalars(select(Interview))).one()
            first = list(interview.questions)

            # A start whose page never opened a call heard nothing: no rewrite.
            await client.post(f"/interviews/{token}/start", json={"consent": True})
            interview.call_id = "rtc_1"
            await db.commit()

            llm.script(FRESH)
            started = await client.post(f"/interviews/{token}/start", json={"consent": True})

            assert started.status_code == HTTPStatus.OK
            assert len(llm.asked) == 1
            assert ASKED[0] in llm.asked[0].prompt
            db.expire_all()
            interview = (await db.scalars(select(Interview))).one()
            assert script.technical_of(interview.questions) == FRESH.questions
            assert interview.retired_questions == ASKED
            others = [q for q in first if q not in ASKED]
            assert [q for q in interview.questions if q not in FRESH.questions] == others
            assert started.json()["questionCount"] == len(interview.questions)

    asyncio.run(check())


def test_a_model_that_does_not_answer_falls_back_to_the_technical_ones_only() -> None:
    """The link still goes; it asks what was written for the HR, and only the
    technical questions of those, never "what draws you to this role?"."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            application = await db.get(Application, application_id)
            assert application is not None
            application.cv_parsed_text = CV
            application.prescreen_questions = [
                {"category": "HR", "text": "What draws you to this role?"},
                {"category": "TECHNICAL", "text": "Tell me about SEO."},
            ]
            await db.commit()
            inbox = Inbox()

            await _invite(db, hr_user_id, application_id, inbox)

            assert len(inbox.interview_links) == 1
            interview = (await db.scalars(select(Interview))).one()
            assert script.technical_of(interview.questions) == ["Tell me about SEO."]

    asyncio.run(check())


def test_the_link_opens_the_page_and_starts_a_session_we_configured() -> None:
    async def check() -> None:
        voice = FakeVoiceClient()
        async with committing_api(voice=voice) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            inbox = Inbox()
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)

            page = (await client.get(f"/interviews/{token}")).json()
            assert page["state"] == InterviewStatus.INVITED
            assert (page["firstName"], page["jobTitle"], page["company"]) == (
                "Priya",
                "Content Writer",
                "Tijori Cloud",
            )
            assert (await client.get("/interviews/not-a-real-token")).status_code == 404

            refused = await client.post(f"/interviews/{token}/start", json={"consent": False})
            assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

            started = await client.post(f"/interviews/{token}/start", json={"consent": True})
            assert started.status_code == HTTPStatus.OK
            body = started.json()
            # No key and no script (2026-10-01): the questions, the hike cap
            # and the pay band never reach the candidate's browser.
            assert set(body) == {"attempt", "questionCount", "maxSeconds"}
            assert (body["attempt"], body["maxSeconds"]) == (1, 600)
            assert voice.opened == []

            # No camera, no call (2026-09-29): nothing is opened, nothing paid.
            unseen = await client.post(f"/interviews/{token}/call", json={"sdp": "v=0 offer"})
            assert unseen.status_code == HTTPStatus.CONFLICT
            assert unseen.json()["code"] == "CAMERA_REQUIRED"
            assert voice.opened == []
            await client.post(f"/interviews/{token}/photo", **_photo())

            # The server opens the call from the page's offer, with our key.
            call = await client.post(f"/interviews/{token}/call", json={"sdp": "v=0 offer"})
            assert call.status_code == HTTPStatus.OK
            assert call.json() == {"answerSdp": "v=0 fake answer"}
            assert voice.opened[0]["offer"] == "v=0 offer"
            # The instructions and the voice are ours, not the page's: India's
            # voice, every question in order, the role, and no pay.
            assert voice.opened[0]["voice"] == "gleam"
            brief = voice.opened[0]["instructions"]
            assert "Content Writer" in brief and '"Hi Priya, this is Maya' in brief
            # The opening in these tests is hybrid, in Mumbai.
            assert "hybrid" in brief and "Mumbai" in brief
            assert not re.search(r"\b(6|10)(\.0+)? LPA", brief)
            interview = (await db.scalars(select(Interview))).one()
            positions = [brief.index(question) for question in interview.questions]
            assert positions == sorted(positions)

            # Once per start: a second call would be a second paid session.
            again = await client.post(f"/interviews/{token}/call", json={"sdp": "v=0 offer"})
            assert again.json()["code"] == "CALL_ALREADY_OPEN"

    asyncio.run(check())


async def _connected(
    client: AsyncClient, db: AsyncSession, voice: FakeVoiceClient
) -> tuple[str, UUID]:
    """A candidate who started, and whose page opened the call; the line has
    heard whatever `voice.events` says by the time this returns."""
    hr_user_id, application_id = await _in_telephonic_round(client, db)
    inbox = Inbox()
    await _invite(db, hr_user_id, application_id, inbox)
    token = _token(inbox)
    await client.post(f"/interviews/{token}/start", json={"consent": True})
    # The first photo, which the call needs to open.
    await client.post(f"/interviews/{token}/photo", **_photo())
    opened = await client.post(f"/interviews/{token}/call", json={"sdp": "v=0 offer"})
    assert opened.status_code == HTTPStatus.OK
    for _ in range(50):
        db.expire_all()
        interview = (await db.scalars(select(Interview))).one()
        if interview.heard_state != HeardState.LISTENING:
            break
        await asyncio.sleep(0.02)
    return token, interview.id


def _answers(sends: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """How the server answered her tool calls."""
    return [
        json.loads(event["item"]["output"])
        for event in sends
        if event.get("item", {}).get("type") == "function_call_output"
    ]


def _replies(sends: list[dict[str, Any]]) -> list[str]:
    """The replies the server asked her for, in its words, with no tool."""
    return [
        event["response"]["instructions"]
        for event in sends
        if event["type"] == "response.create" and "response" in event
    ]


OPENING_SAID = "Just so you know, I'm an AI assistant, and this call is recorded. Good time?"


def test_what_the_interviewer_says_is_checked_and_a_slip_goes_to_the_hr() -> None:
    def said(*lines: str) -> list[dict[str, Any]]:
        return [{"role": "interviewer", "question": None, "text": line} for line in lines]

    disclosed = "I'm an AI assistant, and this call is recorded for the hiring team."
    assert assessment.interviewer_slips(said(disclosed, "Got it.")) == []
    assert assessment.interviewer_slips(said("Hi, how are you?")) == [
        "The interviewer did not clearly say she is an AI and the call is recorded."
    ]
    assert "outcome" in assessment.interviewer_slips(said(disclosed, "Great, you have passed!"))[0]
    assert "salary figure" in assessment.interviewer_slips(said(disclosed, "We offer 12 LPA."))[0]
    assert "salary figure" in assessment.interviewer_slips(said(disclosed, "It pays AED 9000."))[0]
    # A call heard before she replied by herself has none of her lines.
    assert assessment.interviewer_slips([{"question": 0, "text": "I write guides."}]) == []


def test_a_line_that_cannot_be_opened_is_lost() -> None:
    async def check() -> None:
        voice = FakeVoiceClient(line_fails=True)
        async with committing_api(voice=voice) as (client, db):
            _, interview_id = await _connected(client, db, voice)

            interview = await db.get(Interview, interview_id)
            assert interview is not None
            assert interview.heard_state == HeardState.LOST

    asyncio.run(check())


def test_a_call_is_ended_by_the_server_at_its_time_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The page's timer is only the page's: a call still open past the
    interview's length is ended by the server, and what was said stands."""
    monkeypatch.setattr(listener, "OVERRUN_SECONDS", 0)
    monkeypatch.setattr(listener, "DRAIN_SECONDS", 0.2)

    class Endless(FakeVoiceClient):
        async def listen(self, call_id: str) -> AsyncIterator[dict[str, Any]]:
            yield _them("Still talking.", 0, 1000)
            await asyncio.Event().wait()

    async def check() -> None:
        voice = Endless()
        async with committing_api(voice=voice) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            inbox = Inbox()
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)
            await client.post(f"/interviews/{token}/start", json={"consent": True})
            await client.post(f"/interviews/{token}/photo", **_photo())
            over_at_once = _settings().model_copy(update={"interview_max_seconds": 0})
            opened = await service.open_call(
                db, await emptied_redis(), voice, over_at_once, "203.0.113.5", token, "v=0"
            )
            await db.commit()
            engine = create_async_engine(TEST_DATABASE_URL)
            try:
                await CallListeners(voice, async_sessionmaker(engine)).hear(opened)
            finally:
                await engine.dispose()

            db.expire_all()
            interview = await db.get(Interview, opened.interview_id)
            assert interview is not None
            assert voice.hung_up == [opened.call_id]
            assert interview.heard_state == HeardState.HEARD
            assert interview.heard is not None
            assert interview.heard[0]["text"] == "Still talking."

    asyncio.run(check())


def test_the_link_is_used_up_only_by_a_completed_call() -> None:
    """Starting twice is fine, a bad moment, a dropped line. Sending the
    recording completes it, and after that the link says so."""

    async def check() -> None:
        async with committing_api(voice=FakeVoiceClient()) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            inbox = Inbox()
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)

            early = await client.post(f"/interviews/{token}/recording", **_recording([0]))
            assert early.status_code == HTTPStatus.CONFLICT

            for _ in range(2):
                started = await client.post(f"/interviews/{token}/start", json={"consent": True})
                assert started.status_code == HTTPStatus.OK

            sent = await client.post(f"/interviews/{token}/recording", **_recording([1000, 5000]))
            assert sent.status_code == HTTPStatus.ACCEPTED

            again = await client.post(f"/interviews/{token}/start", json={"consent": True})
            assert again.status_code == HTTPStatus.CONFLICT
            assert again.json()["code"] == "INTERVIEW_COMPLETED"
            db.expire_all()
            interview = (await db.scalars(select(Interview))).one()
            assert (interview.status, interview.attempts) == (InterviewStatus.COMPLETED, 2)

    asyncio.run(check())


def test_a_recording_over_the_cap_is_refused_and_nothing_is_kept() -> None:
    """Read only one byte past the cap, so an oversized part costs a bounded
    amount of memory, and refused whole rather than truncated and kept."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store, voice=FakeVoiceClient()) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            inbox = Inbox()
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)
            await client.post(f"/interviews/{token}/start", json={"consent": True})

            too_big = b"x" * (service.MAX_RECORDING_BYTES + 1)
            sent = await client.post(
                f"/interviews/{token}/recording",
                files=[
                    ("call", ("call.webm", too_big, WEBM)),
                    ("microphone", ("microphone.webm", b"the candidate", WEBM)),
                ],
                data={"question_marks": json.dumps([1000])},
            )

            assert sent.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert not [name for name in store.objects if name.startswith("interviews/")]
            db.expire_all()
            interview = (await db.scalars(select(Interview))).one()
            assert interview.status == InterviewStatus.INVITED

    asyncio.run(check())


def test_sending_recordings_is_rate_limited_per_address(monkeypatch: pytest.MonkeyPatch) -> None:
    """Counted before the link is looked up, so guessing tokens with a large
    body spends the caller's quota like any other attempt."""
    monkeypatch.setattr(service, "RECORDING_PER_IP", 2)

    async def check() -> None:
        async with committing_api() as (client, _db):
            answers = [
                (await client.post("/interviews/not-a-real-token/recording", **_recording([0])))
                for _ in range(3)
            ]

            assert [answer.status_code for answer in answers] == [
                HTTPStatus.NOT_FOUND,
                HTTPStatus.NOT_FOUND,
                HTTPStatus.TOO_MANY_REQUESTS,
            ]

    asyncio.run(check())


def test_a_made_up_link_is_refused_before_its_upload_is_parsed() -> None:
    """A body that is not even valid multipart gets the link's 404, not a
    parsing error: the link is checked before the upload is read at all."""

    async def check() -> None:
        async with committing_api() as (client, _db):
            answer = await client.post(
                "/interviews/not-a-real-token/recording",
                content=b"this is not multipart at all",
                headers={"Content-Type": "multipart/form-data; boundary=nothing"},
            )

            assert answer.status_code == HTTPStatus.NOT_FOUND

    asyncio.run(check())


def test_starts_at_once_cannot_pass_the_attempt_cap() -> None:
    """Each start mints a paid session; the count is read, checked and raised
    under a lock, so parallel starts on the last attempt get one between them."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, inbox)
            interview = (await db.scalars(select(Interview))).one()
            interview.attempts = service.MAX_ATTEMPTS - 1
            await db.commit()
            token = _token(inbox)

            answers = await asyncio.gather(
                *(
                    client.post(f"/interviews/{token}/start", json={"consent": True})
                    for _ in range(3)
                )
            )

            codes = sorted(answer.status_code for answer in answers)
            assert codes == [HTTPStatus.OK, HTTPStatus.CONFLICT, HTTPStatus.CONFLICT]

    asyncio.run(check())


def test_a_resend_replaces_the_link() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, inbox)
            old = _token(inbox)

            resent = await client.post(f"/applications/{application_id}/interview")
            assert resent.status_code == HTTPStatus.CREATED

            gone = await client.post(f"/interviews/{old}/start", json={"consent": True})
            assert gone.json()["code"] == "INTERVIEW_REPLACED"
            assert (await client.get(f"/interviews/{_token(inbox)}")).json()["state"] == "INVITED"

    asyncio.run(check())


def test_a_resend_asks_the_same_technical_questions_without_a_model_call() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _with_cv(db, application_id)
            llm = FakeLlmClient()
            llm.script(WRITTEN)
            await _invite(db, hr_user_id, application_id, inbox, llm)

            # The API's model has nothing scripted: a call to it would fall
            # back to "Tell me about SEO.", which is how this would show.
            resent = await client.post(f"/applications/{application_id}/interview")

            assert resent.status_code == HTTPStatus.CREATED
            started = await client.post(
                f"/interviews/{_token(inbox)}/start", json={"consent": True}
            )
            assert started.status_code == HTTPStatus.OK
            db.expire_all()
            live = (
                await db.scalars(
                    select(Interview).where(Interview.status == InterviewStatus.INVITED)
                )
            ).one()
            assert script.technical_of(live.questions) == ASKED

    asyncio.run(check())


def test_a_resend_after_a_started_call_asks_new_technical_questions() -> None:
    """A candidate who heard the questions, hung up and asked for a new link
    must not get the same ones back (2026-10-01). The new link keeps the old
    ones as retired, so its own restarts avoid them too."""

    async def check() -> None:
        inbox = Inbox()
        llm = FakeLlmClient()
        async with committing_api(mailer=inbox, llm=llm) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _with_cv(db, application_id)
            written = FakeLlmClient()
            written.script(WRITTEN)
            await _invite(db, hr_user_id, application_id, inbox, written)
            await client.post(f"/interviews/{_token(inbox)}/start", json={"consent": True})

            llm.script(FRESH)
            resent = await client.post(f"/applications/{application_id}/interview")

            assert resent.status_code == HTTPStatus.CREATED
            assert ASKED[0] in llm.asked[0].prompt
            db.expire_all()
            live = (
                await db.scalars(
                    select(Interview).where(Interview.status == InterviewStatus.INVITED)
                )
            ).one()
            assert script.technical_of(live.questions) == FRESH.questions
            assert live.retired_questions == ASKED

    asyncio.run(check())


async def _job_of(db: AsyncSession, application_id: UUID) -> UUID:
    application = await db.get(Application, application_id)
    assert application is not None and application.job_id is not None
    return application.job_id


def test_a_paused_or_archived_opening_holds_its_links_until_it_is_back() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)
            job_id = await _job_of(db, application_id)

            await client.patch(f"/jobs/{job_id}", json={"status": "HOLD"})
            assert (await client.get(f"/interviews/{token}")).json()["state"] == "PAUSED"
            paused = await client.post(f"/interviews/{token}/start", json={"consent": True})
            assert paused.json()["code"] == "INTERVIEW_PAUSED"

            await client.patch(f"/jobs/{job_id}", json={"status": "OPEN"})
            await client.post(f"/jobs/{job_id}/archive")
            assert (await client.get(f"/interviews/{token}")).json()["state"] == "PAUSED"

            # Restored, the same link works again: nothing was cancelled.
            await client.post(f"/jobs/{job_id}/restore")
            assert (await client.get(f"/interviews/{token}")).json()["state"] == "INVITED"
            started = await client.post(f"/interviews/{token}/start", json={"consent": True})
            assert started.status_code == HTTPStatus.OK

    asyncio.run(check())


def test_closing_an_opening_cancels_its_links_without_emailing_anyone() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)
            sent = len(inbox.interview_links)

            closed = await client.patch(
                f"/jobs/{await _job_of(db, application_id)}", json={"status": "CLOSED"}
            )
            assert closed.status_code == HTTPStatus.OK

            db.expire_all()
            interview = (await db.scalars(select(Interview))).one()
            assert interview.status == InterviewStatus.CANCELLED
            assert len(inbox.interview_links) == sent
            assert (await client.get(f"/interviews/{token}")).json()["state"] == "ROLE_FILLED"
            refused = await client.post(f"/interviews/{token}/start", json={"consent": True})
            assert refused.json()["code"] == "INTERVIEW_ROLE_FILLED"
            # Nor can the HR send a fresh one for a role that is over.
            resent = await client.post(f"/applications/{application_id}/interview")
            assert resent.json()["code"] == "JOB_NOT_RECRUITING"

    asyncio.run(check())


def test_closing_leaves_a_call_under_way_to_finish() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)
            started = await client.post(f"/interviews/{token}/start", json={"consent": True})
            assert started.status_code == HTTPStatus.OK

            await client.patch(
                f"/jobs/{await _job_of(db, application_id)}", json={"status": "CLOSED"}
            )

            # No second attempt on a closed role, but the call in progress is kept.
            again = await client.post(f"/interviews/{token}/start", json={"consent": True})
            assert again.json()["code"] == "INTERVIEW_ROLE_FILLED"
            sent = await client.post(f"/interviews/{token}/recording", **_recording([0, 1000]))
            assert sent.status_code == HTTPStatus.ACCEPTED

    asyncio.run(check())


def test_resuming_sends_a_link_to_whoever_reached_the_round_while_paused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queued: list[UUID] = []
    monkeypatch.setattr(
        "app.features.jobs.routes.queue_interview_invite",
        lambda _queue, _hr_user_id, application_id: queued.append(application_id),
    )

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            _, application_id = await _in_telephonic_round(client, db)
            job_id = await _job_of(db, application_id)
            await client.patch(f"/jobs/{job_id}", json={"status": "HOLD"})
            assert queued == []

            await client.patch(f"/jobs/{job_id}", json={"status": "OPEN"})
            assert queued == [application_id]

            # Archived and restored while open: the same, and still once per
            # candidate, since the task finds a link already sent.
            await client.post(f"/jobs/{job_id}/archive")
            await client.post(f"/jobs/{job_id}/restore")
            assert queued == [application_id, application_id]

    asyncio.run(check())


def test_an_opening_that_is_not_recruiting_sends_no_new_link() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await client.patch(
                f"/jobs/{await _job_of(db, application_id)}", json={"status": "HOLD"}
            )

            await _invite(db, hr_user_id, application_id, inbox)

            assert inbox.interview_links == []
            assert (await db.scalars(select(Interview))).first() is None

    asyncio.run(check())


async def _second_in_round(client: AsyncClient, db: AsyncSession, job_id: UUID) -> UUID:
    """Another candidate of the same opening, in the telephonic round."""
    uploaded = await client.post(
        f"/jobs/{job_id}/applications",
        files=[("files", ("arjun.pdf", b"%PDF-1.7 another CV\n%%EOF", PDF_TYPE))],
    )
    application_id = UUID(uploaded.json()["accepted"][0]["applicationId"])
    db.expire_all()
    application = await db.get(Application, application_id)
    assert application is not None
    application.candidate_name = "Arjun Rao"
    application.candidate_email = "arjun@example.test"
    application.status = ApplicationStatus.TELEPHONIC_ROUND
    application.prescreen_questions = [{"category": "TECHNICAL", "text": "Tell me about SEO."}]
    await db.commit()
    return application_id


def test_an_opening_with_ai_calls_off_sends_no_link_until_switched_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queued: list[UUID] = []
    monkeypatch.setattr(
        "app.features.jobs.routes.queue_interview_invite",
        lambda _queue, _hr_user_id, application_id: queued.append(application_id),
    )

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            job_id = await _job_of(db, application_id)
            off = await client.patch(f"/jobs/{job_id}", json={"aiCallsEnabled": False})
            assert off.json()["aiCallsEnabled"] is False

            await _invite(db, hr_user_id, application_id, inbox)
            assert inbox.interview_links == []
            assert (await client.get("/free-plan")).json()["aiPhoneScreens"]["used"] == 0

            # Switched back on: whoever waits in the round is sent a link.
            await client.patch(f"/jobs/{job_id}", json={"aiCallsEnabled": True})
            assert queued == [application_id]

            # On or off, never cleared.
            cleared = await client.patch(f"/jobs/{job_id}", json={"aiCallsEnabled": None})
            assert cleared.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())


def test_a_call_limit_set_before_its_removal_holds_nobody_back() -> None:
    """The per-opening limit went on 2026-10-05; openings that had one keep
    the column's value, and it must not stop a link."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, first = await _in_telephonic_round(client, db)
            job_id = await _job_of(db, first)
            second = await _second_in_round(client, db, job_id)
            job = await db.get(Job, job_id)
            assert job is not None
            job.ai_call_limit = 1
            await db.commit()

            await _invite(db, hr_user_id, first, inbox)
            await _invite(db, hr_user_id, second, inbox)

            assert len(inbox.interview_links) == 2
            stats = await client.get(f"/jobs/{job_id}/applications/stats")
            assert stats.json()["aiCallsUsed"] == 2
            assert "aiCallLimit" not in (await client.get(f"/jobs/{job_id}")).json()

    asyncio.run(check())


def test_the_hr_reads_how_many_free_ai_phone_screens_are_left() -> None:
    """What the page reads to warn before a move that would get no call."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            before = (await client.get("/free-plan")).json()["aiPhoneScreens"]
            await _invite(db, hr_user_id, application_id, inbox)
            after = (await client.get("/free-plan")).json()["aiPhoneScreens"]

            assert before == {"used": 0, "allowance": _settings().free_interview_allowance}
            assert after["used"] == 1

    asyncio.run(check())


# What the server's line heard on a call where the candidate answered
# questions 1 and 2, as the listener stores it.
HEARD_ON_THE_CALL = [
    {"question": 0, "text": "I write buyer guides for finance teams.", "startMs": 3000},
    {"question": 1, "text": "I like the fintech audience.", "startMs": 11000},
]


async def _completed(
    client: AsyncClient,
    db: AsyncSession,
    store: InMemoryObjectStore,
    *,
    heard: HeardState | None = HeardState.HEARD,
) -> tuple[UUID, UUID, UUID]:
    """A candidate who has done the interview and uploaded it. `heard` is
    what the server's line made of the call: HEARD (the default) is
    `HEARD_ON_THE_CALL`, heard to the end; None is a call it never heard."""
    hr_user_id, application_id = await _in_telephonic_round(client, db)
    inbox = Inbox()
    await _invite(db, hr_user_id, application_id, inbox)
    token = _token(inbox)
    await client.post(f"/interviews/{token}/start", json={"consent": True})
    # One mark per question: a call that got through all six.
    every_question = [2000, 10000, 20000, 30000, 40000, 50000]
    sent = await client.post(f"/interviews/{token}/recording", **_recording(every_question))
    assert sent.status_code == HTTPStatus.ACCEPTED
    db.expire_all()
    interview = (await db.scalars(select(Interview))).one()
    assert len(interview.questions) == len(every_question)
    if heard is not None:
        interview.heard = HEARD_ON_THE_CALL if heard == HeardState.HEARD else []
        interview.heard_state = heard
        interview.heard_until = interview.completed_at
        await db.commit()
    return hr_user_id, application_id, interview.id


async def _score(
    db: AsyncSession,
    store: InMemoryObjectStore,
    hr_user_id: UUID,
    interview_id: UUID,
    marks: Assessment,
    inbox: Inbox,
    *,
    upload: list[Segment] | None = None,
) -> FakeLlmClient:
    """Scores the interview; `upload` is what the uploaded recording says, if
    a test needs it to say something other than the call did."""
    voice = _voice()
    if upload is not None:
        voice.segments = upload
    llm = FakeLlmClient()
    llm.script(marks)
    await service.score(
        db, Scope(db, hr_user_id), store, voice, llm, inbox, _settings(), interview_id
    )
    await db.commit()
    return llm


def _voice() -> FakeVoiceClient:
    voice = FakeVoiceClient()
    voice.segments = [
        Segment(3.0, 8.0, "I write buyer guides for finance teams."),
        Segment(11.0, 14.0, "I like the fintech audience."),
    ]
    return voice


@asynccontextmanager
async def _worker_sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Sessions of their own, as the worker has, over the committing database."""
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


def test_a_forged_upload_changes_nothing_the_call_is_what_is_marked() -> None:
    """The browser uploads a recording of perfect answers; the server heard
    something else on the call. What is sent to the marker is what the call
    heard, as data, never the upload."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, _, interview_id = await _completed(client, db, store)
            forged = [Segment(3.0, 60.0, "Twelve years leading payments teams, perfect fit")]

            llm = await _score(
                db, store, hr_user_id, interview_id, _marks(*(9,) * 6), Inbox(), upload=forged
            )

            asked = llm.asked[0]
            assert asked.data is not None and "buyer guides" in asked.data
            assert "Twelve years" not in asked.data
            assert "buyer guides" not in asked.prompt

    asyncio.run(check())


@pytest.mark.parametrize(
    ("heard", "why"),
    [
        (None, "could not hear the whole call"),
        (HeardState.LOST, "could not hear the whole call"),
        (HeardState.TAMPERED, "tried to change the interviewer"),
    ],
)
def test_a_call_the_server_did_not_hear_goes_to_the_hr_however_it_marks(
    heard: HeardState | None, why: str
) -> None:
    """Marked from the upload for the HR to read, and never a pass: an upload
    moves nobody."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, application_id, interview_id = await _completed(
                client, db, store, heard=heard
            )

            await _score(db, store, hr_user_id, interview_id, _marks(*(10,) * 6), Inbox())

            db.expire_all()
            interview = await db.get(Interview, interview_id)
            application = await db.get(Application, application_id)
            assert interview is not None and application is not None
            assert interview.result == InterviewResult.UNSURE
            assert application.status == ApplicationStatus.TELEPHONIC_ROUND
            assert interview.summary is not None and why in interview.summary

    asyncio.run(check())


def test_a_line_still_open_long_after_the_call_ended_is_taken_as_lost() -> None:
    """A listener that died without storing anything must not hold the result
    up for ever: once the call is well over, the HR decides."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, _, interview_id = await _completed(
                client, db, store, heard=HeardState.LISTENING
            )
            interview = await db.get(Interview, interview_id)
            assert interview is not None and interview.completed_at is not None
            interview.completed_at -= service.LINE_GIVEN_UP_AFTER + timedelta(seconds=1)
            await db.commit()

            await _score(db, store, hr_user_id, interview_id, _marks(*(10,) * 6), Inbox())

            db.expire_all()
            interview = await db.get(Interview, interview_id)
            assert interview is not None
            assert interview.result == InterviewResult.UNSURE

    asyncio.run(check())


def test_scoring_waits_for_the_line_to_close() -> None:
    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, _, interview_id = await _completed(
                client, db, store, heard=HeardState.LISTENING
            )

            with pytest.raises(service.StillListening):
                await _score(db, store, hr_user_id, interview_id, _marks(*(9,) * 6), Inbox())

    asyncio.run(check())


@pytest.mark.parametrize(
    ("scores", "result", "status"),
    [
        ((8,) * 6, InterviewResult.PASS, ApplicationStatus.SHORTLISTED),
        ((2,) * 6, InterviewResult.FAIL, ApplicationStatus.REJECTED),
        ((6,) * 6, InterviewResult.UNSURE, ApplicationStatus.TELEPHONIC_ROUND),
    ],
)
def test_the_score_moves_the_candidate_and_tells_the_hr(
    scores: tuple[int, ...], result: InterviewResult, status: ApplicationStatus
) -> None:
    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, application_id, interview_id = await _completed(client, db, store)
            inbox = Inbox()

            await _score(db, store, hr_user_id, interview_id, _marks(*scores), inbox)

            db.expire_all()
            interview = await db.get(Interview, interview_id)
            application = await db.get(Application, application_id)
            assert interview is not None and application is not None
            assert interview.result == result
            assert application.status == status
            # Placed under the questions from our own transcription.
            assert interview.answers is not None
            assert interview.answers[0]["answer"] == "I write buyer guides for finance teams."
            # The candidate-only track is gone once transcribed; the call stays.
            assert interview.microphone_uri is None
            assert interview.recording_uri in store.objects
            # Emailed on a pass or a "needs your decision", never on a
            # rejection (2026-10-03).
            emailed = result != InterviewResult.FAIL
            assert [to for to, _ in inbox.interview_results] == ([EMAIL] if emailed else [])

    asyncio.run(check())


@pytest.mark.parametrize(
    ("rights", "result"),
    [("ALLOWED", InterviewResult.PASS), ("NEEDS_VISA", InterviewResult.UNSURE)],
)
def test_a_candidate_who_is_not_eligible_is_left_to_the_hr(
    rights: str, result: InterviewResult
) -> None:
    """2026-10-11: a role that needs the right to work there and sponsors no
    visa never passes a candidate who needs one, however well they answered:
    the HR decides, and is told why."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, application_id, interview_id = await _completed(client, db, store)
            job = await db.get(Job, await _job_of(db, application_id))
            interview = await db.get(Interview, interview_id)
            assert job is not None and interview is not None
            job.needs_work_rights = True
            where = script.where_question(
                country_name="India", place=None, remote=False, abroad=True, needs_work_rights=True
            )
            assert where is not None
            interview.questions = [*interview.questions, where]
            interview.question_weights = [*(interview.question_weights or []), 0]
            interview.question_marks = [*(interview.question_marks or []), 60000]
            await db.commit()
            marks = _marks(*(8,) * 7)
            marks.work_rights = assessment.WorkRights(rights)

            await _score(db, store, hr_user_id, interview_id, marks, Inbox())

            db.expire_all()
            scored = await db.get(Interview, interview_id)
            assert scored is not None and scored.result == result
            eligible = "Not eligible" not in (scored.summary or "")
            assert eligible == (result == InterviewResult.PASS)

    asyncio.run(check())


def test_a_call_is_marked_against_its_opening_bar_and_says_so() -> None:
    """Sevens pass the default bar; at an 80% bar the same call is the HR's to
    decide, and the summary says what the bar asked for."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, application_id, interview_id = await _completed(client, db, store)
            job = await db.get(Job, await _job_of(db, application_id))
            assert job is not None
            job.min_match_percent = 80
            await db.commit()

            marks = _marks(*(7,) * 6)
            marks.highlights = ["Already in Pune", " "]
            marks.follow_ups = ["Asked about the salary hike"]
            inbox = Inbox()
            await _score(db, store, hr_user_id, interview_id, marks, inbox)

            db.expire_all()
            interview = await db.get(Interview, interview_id)
            assert interview is not None
            assert interview.result == InterviewResult.UNSURE
            assert interview.summary is not None
            # Out of 100 by the link's weights (2026-10-02).
            assert interview.summary.startswith("Notice period was not given. Score ")
            assert "/100; this opening's 80% bar passes at 80 and rejects under 50." in (
                interview.summary
            )
            # The email's two boxes (2026-10-03): the app's flags lead what to
            # check, and the bar is a plain fact.
            assert interview.highlights == ["Already in Pune"]
            summary, facts, good_signs, to_check = inbox.interview_result_bodies[0]
            assert summary == "A summary."
            assert facts[0].startswith("Score 70/100")
            assert good_signs == ["Already in Pune"]
            assert to_check == ["Notice period was not given.", "Asked about the salary hike"]

    asyncio.run(check())


def test_the_hr_reads_the_interview_and_plays_the_recording() -> None:
    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, application_id, interview_id = await _completed(client, db, store)
            await _score(db, store, hr_user_id, interview_id, _marks(*(8,) * 6), Inbox())

            read = (await client.get(f"/applications/{application_id}/interview")).json()
            assert read["result"] == "PASS"
            # The score the result was decided on, out of 100 (2026-10-02).
            assert read["score"] == 80
            assert read["hasRecording"] is True
            assert read["answers"][1]["answer"] == "I like the fintech audience."
            # Each question's points of its weight, which the score is out of:
            # without them the page showed marks out of 10 beside it.
            weighted = [a for a in read["answers"] if a["weight"] is not None]
            assert weighted
            earned = sum(a["points"] for a in weighted)
            possible = sum(a["weight"] for a in weighted)
            assert 100 * earned / possible == pytest.approx(read["score"], abs=1)
            # The summary in its two parts: the app's notes, then the model's.
            assert read["notes"]
            assert read["notes"][-1].startswith("Score ")
            assert read["narrative"] == "A summary."

            played = await client.get(f"/applications/{application_id}/interview/recording")
            assert played.status_code == HTTPStatus.OK
            assert played.content == b"both voices"

    asyncio.run(check())


def test_erasing_a_candidate_deletes_their_recording() -> None:
    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            _, _, interview_id = await _completed(client, db, store)
            db.expire_all()
            interview = await db.get(Interview, interview_id)
            assert interview is not None
            recording = interview.recording_uri

            erased = await client.post("/candidates/erasure", json={"email": "priya@example.test"})

            assert erased.status_code == HTTPStatus.OK
            assert recording not in store.objects
            db.expire_all()
            assert (await db.scalars(select(Interview))).first() is None

    asyncio.run(check())


def test_the_retention_purge_forgets_what_the_server_heard() -> None:
    """The row outlives the purge; the candidate's words on it do not."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            _, application_id, interview_id = await _completed(client, db, store)
            db.expire_all()
            interview = await db.get(Interview, interview_id)
            assert interview is not None
            interview.heard = [{"question": 0, "text": "I write guides.", "startMs": 0}]
            interview.notes = ["Salary: 20 LPA now, expects 25 LPA."]
            await db.commit()

            await service.forget_for(db, store, [application_id])
            await db.commit()

            db.expire_all()
            interview = await db.get(Interview, interview_id)
            assert interview is not None
            assert interview.heard is None
            # Salary and notice are theirs too (2026-10-03).
            assert interview.notes is None

    asyncio.run(check())


def test_a_quote_from_another_answer_is_kept() -> None:
    """Notice periods get mentioned mid-way through describing a job; the quote
    backing the notice-period mark can come from there."""
    heard = [
        assessment.Heard("What do you do?", "I write guides. My notice is thirty days.", 0, 1),
        assessment.Heard("Notice period?", "", None, None),
    ]
    marked = Assessment(
        answers=[
            MarkedAnswer(
                number=2, answered=True, score=8, reason="r", quote="notice is thirty days"
            )
        ],
        summary="s",
    )

    assert assessment.stored(marked, heard)[1]["quote"] == "notice is thirty days"


def test_the_hr_decides_out_of_the_round_only_once_the_interview_has_a_result() -> None:
    """While a call is under way, moving the candidate on or rejecting them
    waits; once the interview is scored as needing a decision, it is the HR's."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, Inbox())
            interview = (await db.scalars(select(Interview))).one()
            interview.started_at = datetime.now(UTC)
            await db.commit()

            async def decide(verdict: str) -> Any:
                seen = (await client.get(f"/applications/{application_id}")).json()
                return await client.put(
                    f"/applications/{application_id}/decision",
                    json={"decision": verdict, "expectedUpdatedAt": seen["updatedAt"]},
                )

            waiting = await decide("SHORTLISTED")
            assert waiting.status_code == HTTPStatus.CONFLICT
            assert waiting.json()["code"] == "INTERVIEW_PENDING"
            read = (await client.get(f"/applications/{application_id}/interview")).json()
            assert read["awaitingResult"] is True

            db.expire_all()
            interview = (await db.scalars(select(Interview))).one()
            interview.status = InterviewStatus.COMPLETED
            interview.result = InterviewResult.UNSURE
            await db.commit()

            assert (await decide("SHORTLISTED")).status_code == HTTPStatus.OK

    asyncio.run(check())


def test_deciding_before_the_link_is_used_cancels_it_without_an_email() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)
            sent = len(inbox.interview_links)

            seen = (await client.get(f"/applications/{application_id}")).json()
            decided = await client.put(
                f"/applications/{application_id}/decision",
                json={"decision": "REJECTED", "expectedUpdatedAt": seen["updatedAt"]},
            )

            assert decided.status_code == HTTPStatus.OK
            assert len(inbox.interview_links) == sent
            # Told it is not needed, never that they were rejected.
            page = (await client.get(f"/interviews/{token}")).json()
            assert page["state"] == "NO_LONGER_NEEDED"
            refused = await client.post(f"/interviews/{token}/start", json={"consent": True})
            assert refused.json()["code"] == "INTERVIEW_NOT_NEEDED"

    asyncio.run(check())


def test_the_candidate_recording_is_deleted_only_once_the_score_has_committed() -> None:
    """Deleted inside the score, a failure before the commit left the row
    naming a file that was gone, and every retry then failed reading it."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, _, interview_id = await _completed(client, db, store)
            interview = await db.get(Interview, interview_id)
            assert interview is not None and interview.microphone_uri is not None
            microphone = interview.microphone_uri
            llm = FakeLlmClient()
            llm.script(_marks(*(8,) * 6), _marks(*(8,) * 6))

            finished_with = await service.score(
                db, Scope(db, hr_user_id), store, _voice(), llm, Inbox(), _settings(), interview_id
            )
            assert finished_with == microphone
            assert microphone in store.objects
            # The commit that never happened.
            await db.rollback()

            async with _worker_sessions() as sessions:
                score = tasks.score_task(sessions, store, _voice(), llm, Inbox(), _settings())
                await score(str(interview_id), str(hr_user_id))

            assert microphone not in store.objects
            db.expire_all()
            scored = await db.get(Interview, interview_id)
            assert scored is not None and scored.result == InterviewResult.PASS

    asyncio.run(check())


def test_a_recording_missing_from_the_bucket_is_left_to_the_hr() -> None:
    """No retry brings a file back, so the HR decides from what is there. Only
    for a call the server did not hear: one it did is marked without the file."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, application_id, interview_id = await _completed(
                client, db, store, heard=HeardState.LOST
            )
            interview = await db.get(Interview, interview_id)
            assert interview is not None and interview.microphone_uri is not None
            await store.delete(name=interview.microphone_uri)
            inbox = Inbox()

            await service.score(
                db,
                Scope(db, hr_user_id),
                store,
                _voice(),
                FakeLlmClient(),
                inbox,
                _settings(),
                interview_id,
            )
            await db.commit()

            db.expire_all()
            interview = await db.get(Interview, interview_id)
            application = await db.get(Application, application_id)
            assert interview is not None and application is not None
            assert interview.result == InterviewResult.UNSURE
            assert interview.summary == service.UNSCORED_SUMMARY
            assert application.status == ApplicationStatus.TELEPHONIC_ROUND
            assert inbox.interview_results == [(EMAIL, "Needs your decision")]

    asyncio.run(check())


def test_a_call_that_could_not_be_scored_no_longer_holds_up_the_hr() -> None:
    """With the model down for every attempt, the call stayed COMPLETED with
    no result for good, and the HR's decision answered 409 INTERVIEW_PENDING
    for ever. The last failure now hands it to the HR, and moves nobody."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with (
            committing_api(object_store=store) as (client, db),
            _worker_sessions() as sessions,
        ):
            hr_user_id, application_id, interview_id = await _completed(client, db, store)
            inbox = Inbox()
            middleware = tasks.UnscoredInterviewMiddleware(sessions, inbox, _settings())

            async def fail(attempt: int) -> None:
                message = TaskiqMessage(
                    task_id="t",
                    task_name=SCORE_TASK,
                    labels={INTERVIEW_LABEL: str(interview_id), "_retries": str(attempt - 1)},
                    args=[],
                    kwargs={"interview_id": str(interview_id), "hr_user_id": str(hr_user_id)},
                )
                result = TaskiqResult(is_err=True, return_value=None, execution_time=0.0)
                await middleware.on_error(message, result, RuntimeError("the model timed out"))

            await fail(attempt=1)
            db.expire_all()
            waiting = await db.get(Interview, interview_id)
            assert waiting is not None and waiting.result is None

            await fail(attempt=MAX_ATTEMPTS)

            db.expire_all()
            interview = await db.get(Interview, interview_id)
            application = await db.get(Application, application_id)
            assert interview is not None and application is not None
            assert interview.result == InterviewResult.UNSURE
            assert interview.summary == service.UNSCORED_SUMMARY
            assert application.status == ApplicationStatus.TELEPHONIC_ROUND
            assert inbox.interview_results == [(EMAIL, "Needs your decision")]
            read = (await client.get(f"/applications/{application_id}/interview")).json()
            assert read["awaitingResult"] is False

    asyncio.run(check())


async def _heard_but_never_sent(
    client: AsyncClient,
    db: AsyncSession,
    *,
    heard: list[dict[str, Any]],
    ran: timedelta,
    closed_ago: timedelta,
) -> tuple[UUID, UUID, UUID]:
    """A call the server heard whole, `ran` long and its line closed
    `closed_ago`, whose recording never arrived."""
    hr_user_id, application_id = await _in_telephonic_round(client, db)
    inbox = Inbox()
    await _invite(db, hr_user_id, application_id, inbox)
    started = await client.post(f"/interviews/{_token(inbox)}/start", json={"consent": True})
    assert started.status_code == HTTPStatus.OK
    db.expire_all()
    interview = (await db.scalars(select(Interview))).one()
    closed = datetime.now(UTC) - closed_ago
    interview.started_at = closed - ran
    interview.call_id = "rtc_1"
    interview.heard = heard
    interview.heard_state = HeardState.HEARD
    interview.heard_until = closed
    await db.commit()
    return hr_user_id, application_id, interview.id


ANSWERED_THE_LAST = [*HEARD_ON_THE_CALL, {"question": 5, "text": "Next month.", "startMs": 50000}]


@pytest.mark.parametrize(
    ("heard", "ran", "closed_ago", "completed"),
    [
        # The last question answered: a whole interview.
        (ANSWERED_THE_LAST, timedelta(minutes=4), timedelta(minutes=6), True),
        # Out of time before the last question: a whole interview too.
        (HEARD_ON_THE_CALL, timedelta(minutes=10), timedelta(minutes=6), True),
        # Left after two questions: the candidate's to start again.
        (HEARD_ON_THE_CALL, timedelta(minutes=2), timedelta(minutes=6), False),
        # Its upload may still be on the way.
        (ANSWERED_THE_LAST, timedelta(minutes=4), timedelta(minutes=2), False),
        # Long past: no longer looked at.
        (ANSWERED_THE_LAST, timedelta(minutes=4), timedelta(hours=1), False),
    ],
)
def test_a_whole_call_whose_recording_never_came_is_completed_and_scored(
    heard: list[dict[str, Any]], ran: timedelta, closed_ago: timedelta, completed: bool
) -> None:
    """A failed upload, or a tab closed on it, is our failure: the call the
    server heard to its end is completed and scored from that hearing, rather
    than the candidate having to sit the interview again. A call they left
    before the end stays theirs to start again."""

    async def check() -> None:
        store = InMemoryObjectStore()
        broker = create_broker(TEST_REDIS_URL)
        redis = None
        try:
            async with (
                committing_api(object_store=store) as (client, db),
                _worker_sessions() as sessions,
            ):
                hr_user_id, application_id, interview_id = await _heard_but_never_sent(
                    client, db, heard=heard, ran=ran, closed_ago=closed_ago
                )
                # Only what the sweep sends: the setup queued a screening.
                redis = await emptied_redis()

                await tasks.complete_unsent_task(sessions, broker, _settings())()

                db.expire_all()
                interview = await db.get(Interview, interview_id)
                assert interview is not None
                if not completed:
                    assert interview.status == InterviewStatus.INVITED
                    assert await redis.exists(STREAM_NAME) == 0
                    return
                assert interview.status == InterviewStatus.COMPLETED
                assert interview.completed_at == interview.heard_until
                # Its score is queued as an upload's is.
                assert await redis.xlen(STREAM_NAME) == 1

                await _score(db, store, hr_user_id, interview_id, _marks(*(8,) * 6), Inbox())

                db.expire_all()
                interview = await db.get(Interview, interview_id)
                assert interview is not None and interview.result is not None
                assert interview.summary is not None
                assert interview.summary.startswith(service.NO_RECORDING_NOTE)
                read = (await client.get(f"/applications/{application_id}/interview")).json()
                assert read["hasRecording"] is False
        finally:
            await broker.shutdown()
            if redis is not None:
                await redis.aclose()

    asyncio.run(check())


def test_a_call_is_completed_without_its_recording_only_once() -> None:
    """A second sweep over the same call finds it done, and queues nothing."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, _, interview_id = await _heard_but_never_sent(
                client,
                db,
                heard=ANSWERED_THE_LAST,
                ran=timedelta(minutes=4),
                closed_ago=timedelta(minutes=6),
            )
            assert await service.complete_unsent(
                db, Scope(db, hr_user_id), _settings(), interview_id
            )
            await db.commit()
            interview = await db.get(Interview, interview_id)
            assert interview is not None

            assert not await service.complete_unsent(
                db, Scope(db, hr_user_id), _settings(), interview_id
            )

    asyncio.run(check())


def test_the_hr_may_shortlist_a_candidate_the_ai_interview_rejected() -> None:
    """The call's FAIL is advice (2026-09-29): having listened, the HR may
    shortlist them anyway, recorded as an override."""

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id, application_id, interview_id = await _completed(client, db, store)
            await _score(db, store, hr_user_id, interview_id, _marks(*(2,) * 6), Inbox())
            seen = (await client.get(f"/applications/{application_id}")).json()
            assert seen["status"] == ApplicationStatus.REJECTED

            decided = await client.put(
                f"/applications/{application_id}/decision",
                json={"decision": "SHORTLISTED", "expectedUpdatedAt": seen["updatedAt"]},
            )

            assert decided.status_code == HTTPStatus.OK
            assert decided.json()["status"] == ApplicationStatus.SHORTLISTED
            assert decided.json()["overriddenAt"] is not None

    asyncio.run(check())


JPEG = b"\xff\xd8\xff\xe0 a small photo"


def _photo(data: bytes = JPEG) -> dict[str, Any]:
    return {"files": {"photo": ("photo.jpg", data, "image/jpeg")}}


def test_photos_from_the_call_are_kept_for_the_hr_and_forgotten_with_the_candidate() -> None:
    """With consent, a few camera photos during the call (2026-09-29) show the
    HR who they spoke to. Every view is audit-logged, and they go with the
    recording."""

    async def check() -> None:
        store = InMemoryObjectStore()
        voice = FakeVoiceClient()
        async with committing_api(object_store=store, voice=voice) as (client, db):
            token, interview_id = await _connected(client, db, voice)

            # The first was taken before the call opened.
            for _ in range(service.PHOTOS_PER_ATTEMPT - 1):
                sent = await client.post(f"/interviews/{token}/photo", **_photo())
                assert sent.status_code == HTTPStatus.NO_CONTENT
            extra = await client.post(f"/interviews/{token}/photo", **_photo())
            assert extra.status_code == HTTPStatus.CONFLICT
            assert extra.json()["code"] == "INTERVIEW_PHOTOS_TAKEN"

            db.expire_all()
            interview = await db.get(Interview, interview_id)
            assert interview is not None and interview.photos is not None
            application_id = interview.application_id
            read = (await client.get(f"/applications/{application_id}/interview")).json()
            assert read["photoCount"] == service.PHOTOS_PER_ATTEMPT
            viewed = await client.get(f"/applications/{application_id}/interview/photos/0")
            assert viewed.status_code == HTTPStatus.OK
            assert viewed.headers["content-type"] == "image/jpeg"
            assert viewed.content == JPEG
            missing = await client.get(f"/applications/{application_id}/interview/photos/9")
            assert missing.status_code == HTTPStatus.NOT_FOUND
            logged = (
                await db.scalars(select(AuditLog).where(AuditLog.action == service.PHOTO_VIEWED))
            ).all()
            assert len(logged) == 1

            files = [str(item["uri"]) for item in interview.photos]
            await service.forget_for(db, store, [application_id])
            await db.commit()
            assert not any(name in store.objects for name in files)
            db.expire_all()
            interview = await db.get(Interview, interview_id)
            assert interview is not None and interview.photos is None

    asyncio.run(check())


def test_a_photo_is_taken_only_during_an_attempt_and_only_as_a_small_jpeg() -> None:
    async def check() -> None:
        store = InMemoryObjectStore()
        voice = FakeVoiceClient()
        async with committing_api(object_store=store, voice=voice) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            inbox = Inbox()
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)

            early = await client.post(f"/interviews/{token}/photo", **_photo())
            assert early.status_code == HTTPStatus.CONFLICT
            assert early.json()["code"] == "INTERVIEW_NOT_CONNECTED"

            await client.post(f"/interviews/{token}/start", json={"consent": True})
            not_a_photo = await client.post(
                f"/interviews/{token}/photo", **_photo(b"<svg onload=alert(1)>")
            )
            assert not_a_photo.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            too_big = await client.post(
                f"/interviews/{token}/photo", **_photo(JPEG + b"x" * service.MAX_PHOTO_BYTES)
            )
            assert too_big.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

            db.expire_all()
            interview = (await db.scalars(select(Interview))).one()
            interview.started_at = datetime.now(UTC) - timedelta(minutes=30)
            await db.commit()
            late = await client.post(f"/interviews/{token}/photo", **_photo())
            assert late.status_code == HTTPStatus.CONFLICT
            assert late.json()["code"] == "INTERVIEW_NOT_CONNECTED"
            # Nothing refused was kept.
            assert not any(name.startswith(service.PHOTO_FOLDER) for name in store.objects)

    asyncio.run(check())


async def _screens_used(client: AsyncClient) -> int:
    used: int = (await client.get("/free-plan")).json()["aiPhoneScreens"]["used"]
    return used


async def _expire(db: AsyncSession) -> None:
    db.expire_all()
    interview = (await db.scalars(select(Interview))).one()
    interview.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db.commit()


def test_a_link_that_ran_out_unused_gives_its_screen_back_once() -> None:
    """The HR paid for a screen, not for an email (2026-09-29): a link nobody
    started a call on gives it back when it runs out, once however many sweeps
    reach it. A resend of it after that is a new screen."""

    async def check() -> None:
        inbox = Inbox()
        async with (
            committing_api(mailer=inbox) as (client, db),
            _worker_sessions() as sessions,
        ):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, inbox)
            assert await _screens_used(client) == 1
            await _expire(db)

            sweep = tasks.give_back_expired_task(sessions)
            await sweep()
            await sweep()

            assert await _screens_used(client) == 0
            resent = await client.post(f"/applications/{application_id}/interview")
            assert resent.status_code == HTTPStatus.CREATED
            assert await _screens_used(client) == 1

    asyncio.run(check())


def test_a_link_a_call_was_started_on_keeps_its_screen_spent() -> None:
    """A started call is a paid session, whatever became of it."""

    async def check() -> None:
        inbox = Inbox()
        async with (
            committing_api(mailer=inbox) as (client, db),
            _worker_sessions() as sessions,
        ):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, inbox)
            await client.post(f"/interviews/{_token(inbox)}/start", json={"consent": True})
            await _expire(db)

            await tasks.give_back_expired_task(sessions)()

            assert await _screens_used(client) == 1

    asyncio.run(check())


def test_a_resend_moves_the_screen_and_the_old_link_never_gives_it_back() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with (
            committing_api(mailer=inbox) as (client, db),
            _worker_sessions() as sessions,
        ):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, inbox)

            resent = await client.post(f"/applications/{application_id}/interview")
            assert resent.status_code == HTTPStatus.CREATED
            assert await _screens_used(client) == 1
            db.expire_all()
            old = (
                await db.scalars(
                    select(Interview).where(Interview.status == InterviewStatus.CANCELLED)
                )
            ).one()
            assert old.allowance_released_at is not None

            # The new link runs out unused: one screen back, not two.
            live = (
                await db.scalars(
                    select(Interview).where(Interview.status == InterviewStatus.INVITED)
                )
            ).one()
            live.expires_at = datetime.now(UTC) - timedelta(minutes=1)
            await db.commit()
            await tasks.give_back_expired_task(sessions)()
            assert await _screens_used(client) == 0

    asyncio.run(check())


@pytest.mark.parametrize("how", ["closing the opening", "deciding before the call"])
def test_a_link_cancelled_before_any_call_gives_its_screen_back(how: str) -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            await _invite(db, hr_user_id, application_id, inbox)
            assert await _screens_used(client) == 1

            if how == "closing the opening":
                await client.patch(
                    f"/jobs/{await _job_of(db, application_id)}", json={"status": "CLOSED"}
                )
            else:
                seen = (await client.get(f"/applications/{application_id}")).json()
                await client.put(
                    f"/applications/{application_id}/decision",
                    json={"decision": "SHORTLISTED", "expectedUpdatedAt": seen["updatedAt"]},
                )

            assert await _screens_used(client) == 0

    asyncio.run(check())


WEIGHTS = [15, 15, 15, 15, 10, 15, 5, 5, 5]


def test_the_call_is_scored_out_of_a_hundred_by_its_weights() -> None:
    """2026-10-02: each question earns its weight times its mark out of 10,
    notice period and CTC included; unreached questions give their points to
    the ones reached."""
    heard = _heard(9)
    every_eight = _marks(*(8,) * 9)
    assert assessment.weighted_total(every_eight, heard, 9, WEIGHTS) == 80
    # Notice and CTC unanswered: their ten points are lost.
    assert assessment.weighted_total(_marks(*(8,) * 7, None, None), heard, 9, WEIGHTS) == 72
    # Only the first two reached: their marks are the whole score.
    assert assessment.weighted_total(_marks(10, 5), heard, 2, WEIGHTS) == 75

    rows = assessment.stored(every_eight, heard, WEIGHTS)
    assert (rows[1]["weight"], rows[1]["points"]) == (15, 12)
    assert (rows[7]["weight"], rows[7]["points"]) == (5, 4)


def test_each_question_s_points_add_up_to_the_call_s_score() -> None:
    """2026-10-05, a real call: 3/10 of 15 is 4.5, which showed as 4, so the
    rows added up to 44 beside a score of 45. Kept to a tenth, they add up."""
    heard = _heard(9)
    marks = _marks(8, 4, 3, 3, 5, None, 8, 10, 8)
    assert assessment.weighted_total(marks, heard, 9, WEIGHTS) == 45

    rows = assessment.stored(marks, heard, WEIGHTS)
    assert [row["points"] for row in rows] == [12, 6, 4.5, 4.5, 5, 0, 4, 5, 4]
    assert sum(float(str(row["points"])) for row in rows) == 45


def test_the_weighted_score_passes_and_fails_against_the_bar() -> None:
    heard = _heard(9)
    bar = assessment.cutoffs(60)  # pass at 70, reject under 40

    assert assessment.result_of(_marks(*(8,) * 9), heard, bar=bar, weights=WEIGHTS) == (
        InterviewResult.PASS
    )
    # CTC unanswered: over the pass mark, but not every scored question was
    # answered, so it is the HR's to decide.
    assert (
        assessment.result_of(_marks(*(8,) * 8, None), heard, bar=bar, weights=WEIGHTS)
        == InterviewResult.UNSURE
    )
    assert assessment.result_of(_marks(*(6,) * 9), heard, bar=bar, weights=WEIGHTS) == (
        InterviewResult.UNSURE
    )
    assert assessment.result_of(_marks(*(3,) * 9), heard, bar=bar, weights=WEIGHTS) == (
        InterviewResult.FAIL
    )


def test_a_notice_period_past_the_opening_limit_is_a_flag() -> None:
    marked = Assessment(answers=[], summary="", notice_period_days=60)

    class Subject:
        max_notice_days = 30

    assert service._notice_flag(marked, Subject()) == (  # type: ignore[arg-type]
        "Notice: 60 days, and this opening accepts up to 30."
    )
    Subject.max_notice_days = 90
    assert service._notice_flag(marked, Subject()) is None  # type: ignore[arg-type]
    # Not given at all is a flag too (2026-10-03), whatever the limit.
    unsaid = Assessment(answers=[], summary="")
    assert service._notice_flag(unsaid, Subject()) == "Notice period was not given."  # type: ignore[arg-type]


# --- The live call (2026-10-03) ------------------------------------------------


def _her(text: str, at_ms: int = 0) -> dict[str, Any]:
    """A line of hers, as GPT-Live sends it: a piece of transcript."""
    return {"type": "session.output_transcript.delta", "delta": text, "start_ms": at_ms}


def _them(text: str, at_ms: int = 0, end_ms: int | None = None) -> dict[str, Any]:
    return {
        "type": "session.input_transcript.delta",
        "delta": text,
        "start_ms": at_ms,
        "end_ms": end_ms if end_ms is not None else at_ms + 500,
    }


def test_the_server_hears_a_live_call_under_the_questions_her_words_asked() -> None:
    """She runs the call from one prompt (2026-10-03). The server starts her
    greeting, and files each answer under the question her own words asked,
    stored as every call before was."""

    async def check() -> None:
        voice = FakeVoiceClient(
            events=[
                {"type": "session.started"},
                _her("Hi Priya, this is Maya. Is this a good time to talk?", 200),
                _them(" Yes, sure.", 4000),
                _her(f" Okay. {script.ROLE_QUESTION}", 6000),
                _them(" I write buyer guides", 9000),
                _her(" Mm-hmm.", 10000),
                _them(" for finance teams.", 11000, 12000),
                _her(f" Okay, noted. {script.NOTICE_QUESTION}", 13000),
                _them(" Thirty days.", 15000, 16000),
            ]
        )
        async with committing_api(voice=voice) as (client, db):
            _, interview_id = await _connected(client, db, voice)

            # The greeting, the moment the page is on the line.
            assert voice.sent[0]["type"] == "session.commentary.append"
            interview = await db.get(Interview, interview_id)
            assert interview is not None
            assert interview.heard_state == HeardState.HEARD
            notice = interview.questions.index(script.NOTICE_QUESTION)
            assert candidate_lines(interview.heard) == [
                {"question": None, "text": "Yes, sure.", "startMs": 4000, "endMs": 4500},
                {"question": 0, "text": "I write buyer guides", "startMs": 9000, "endMs": 9500},
                {"question": 0, "text": "for finance teams.", "startMs": 11000, "endMs": 12000},
                {"question": notice, "text": "Thirty days.", "startMs": 15000, "endMs": 16000},
            ]
            assert {
                "role": "interviewer",
                "question": 0,
                "text": f"Okay. {script.ROLE_QUESTION}",
            } in (interview.heard or [])

    asyncio.run(check())


def test_a_question_she_hands_over_is_answered_at_once_on_the_line() -> None:
    """GPT-Live hands a question it cannot answer to the server and waits,
    saying "let me put that together" until an answer comes (2026-10-04: a
    candidate's last two minutes went on it). The server answers on that
    delegation straight away: she is here for the interview."""

    async def check() -> None:
        voice = FakeVoiceClient(
            events=[
                {"type": "session.started"},
                _her(f"Okay. {script.ROLE_QUESTION}", 200),
                _them(" What does your company build?", 4000),
                {
                    "type": "session.delegation.created",
                    "offset_ms": 5000,
                    "delegation": {"id": "item_d1", "type": "delegation", "target": "client"},
                },
            ]
        )
        async with committing_api(voice=voice) as (client, db):
            await _connected(client, db, voice)

            answers = [sent for sent in voice.sent if sent.get("delegation_id") == "item_d1"]
            assert len(answers) == 1
            assert answers[0]["type"] == "session.commentary.append"
            assert script.NOT_HERS_TO_ANSWER in answers[0]["content"]

    asyncio.run(check())


def _live(questions: int = 2) -> LiveCall:
    return LiveCall(
        questions=[f"Tell me about topic number {n} please?" for n in range(questions)],
        max_seconds=600,
    )


def _line(call: LiveCall, text: str, at: float) -> list[dict[str, Any]]:
    """A whole line of hers, then the candidate starting to speak."""
    call.take(_her(text), at)
    return call.take(_them(" Okay."), at + 1)


def test_a_question_she_missed_is_asked_before_the_closing_once() -> None:
    call = _live()
    _line(call, "Okay. Tell me about topic number 0 please?", 10)
    assert call.asked == {0}

    sends = _line(call, script.CLOSING, 20)

    assert sends[0]["type"] == "session.commentary.append"
    assert "Tell me about topic number 1 please?" in sends[0]["content"]
    # Once only: still skipped, the closing then stands.
    assert _line(call, script.CLOSING, 30) == []


def test_her_goodbye_ends_the_call_after_it_is_said() -> None:
    call = _live(questions=1)
    _line(call, "Okay. Tell me about topic number 0 please?", 10)
    call.take(_her("Thank you so much for your time. Goodbye, have a nice day."), 40)

    # Her line is over once she has gone quiet.
    call.tick(42)

    assert call.ended == script.COMPLETED
    assert call.hang_up_at == 42 + GOODBYE_SECONDS


def test_a_goodbye_before_any_question_keeps_the_link_for_later() -> None:
    """They asked to talk later: the upload does not use the link up."""
    call = _live()
    _line(call, "No problem, you can open the same link later. Goodbye, have a nice day.", 8)

    assert call.ended == script.NOT_A_GOOD_TIME

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            inbox = Inbox()
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)
            await client.post(f"/interviews/{token}/start", json={"consent": True})
            interview = (await db.scalars(select(Interview))).one()
            interview.heard = [{"role": "event", "kind": ENDED, "reason": script.NOT_A_GOOD_TIME}]
            await db.commit()

            sent = await client.post(f"/interviews/{token}/recording", **_recording([]))

            assert sent.status_code == HTTPStatus.CONFLICT
            assert sent.json()["code"] == "CALL_PAUSED"
            db.expire_all()
            assert (await db.scalars(select(Interview))).one().status == InterviewStatus.INVITED

    asyncio.run(check())


def test_the_server_keeps_time_on_a_live_call() -> None:
    call = _live()
    short = call.tick(600 - 120)
    assert short[0]["type"] == "session.instructions.append"

    up = call.tick(600)

    assert call.ended == script.TIME_UP
    assert up[-1]["type"] == "session.commentary.append" and call.hang_up_at is not None


def test_a_live_call_is_ended_after_her_goodbye_though_events_never_stop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Measured in an eval run 2026-10-03: a live call never goes a second
    without an event, so a clock that only ticked on a quiet second never saw
    her goodbye end, and the call was never ended."""
    from app.features.interviews import hearing, live_call

    monkeypatch.setattr(listener, "TICK_SECONDS", 0.05)
    monkeypatch.setattr(listener, "DRAIN_SECONDS", 0.1)
    monkeypatch.setattr(hearing, "QUIET_SECONDS", 0.2)
    monkeypatch.setattr(live_call, "GOODBYE_SECONDS", 0.1)

    class Busy(FakeVoiceClient):
        async def listen(self, call_id: str) -> AsyncIterator[dict[str, Any]]:
            yield _her(f"Okay. {script.ROLE_QUESTION}")
            yield _them("I write buyer guides.")
            yield _her("Thank you so much for your time. Goodbye, have a nice day.")
            while call_id not in self.hung_up:
                yield {"type": "session.usage.updated"}
                await asyncio.sleep(0.01)

    async def check() -> None:
        voice = Busy()
        async with committing_api(voice=voice) as (client, db):
            hr_user_id, application_id = await _in_telephonic_round(client, db)
            inbox = Inbox()
            await _invite(db, hr_user_id, application_id, inbox)
            token = _token(inbox)
            await client.post(f"/interviews/{token}/start", json={"consent": True})
            await client.post(f"/interviews/{token}/photo", **_photo())
            opened = await service.open_call(
                db, await emptied_redis(), voice, _settings(), "203.0.113.5", token, "v=0"
            )
            await db.commit()
            engine = create_async_engine(TEST_DATABASE_URL)
            try:
                await asyncio.wait_for(
                    CallListeners(voice, async_sessionmaker(engine)).hear(opened), 10
                )
            finally:
                await engine.dispose()

            db.expire_all()
            interview = await db.get(Interview, opened.interview_id)
            assert interview is not None
            assert voice.hung_up == [opened.call_id]
            assert ended_because(interview.heard) == script.COMPLETED

    asyncio.run(check())
