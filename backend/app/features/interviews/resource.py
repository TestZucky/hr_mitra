"""The interview's HTTP contract (D21), the HR's view and the candidate's.

Built by hand from the row, like every response here, so a column added later
does not publish itself, which matters most on this table: the token's hash,
the candidate-only recording and the HR's identity are on the row and in none
of these.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.features.interviews.model import Interview
from app.features.interviews.service import (
    Allowance,
    PublicInterview,
    Started,
    awaiting_result,
    state_of,
)


class AllowanceResponse(BaseModel):
    """The free plan's AI phone screens, sent and allowed."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    used: int
    allowance: int

    @classmethod
    def of(cls, allowance: Allowance) -> "AllowanceResponse":
        return cls(used=allowance.used, allowance=allowance.allowance)


class InterviewAnswer(BaseModel):
    """One question, what the candidate said, and how it was marked."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    question: str
    answer: str
    # Where the answer sits in the recording, so the page can play just it.
    start_ms: int | None
    end_ms: int | None
    answered: bool
    score: int
    reason: str
    quote: str | None


class InterviewResponse(BaseModel):
    """The candidate's interview as the HR sees it on the candidate page."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    # INVITED, COMPLETED, CANCELLED, or EXPIRED, worked out from the date.
    status: str
    # Whether the HR's own step out of the telephonic round waits on this.
    awaiting_result: bool
    created_at: datetime
    email_sent_at: datetime | None
    expires_at: datetime
    attempts: int
    completed_at: datetime | None
    has_recording: bool
    questions: list[str]
    # Null until it has been scored.
    answers: list[InterviewAnswer] | None
    summary: str | None
    result: str | None

    @classmethod
    def of(cls, interview: Interview) -> "InterviewResponse":
        return cls(
            id=interview.id,
            status=state_of(interview),
            awaiting_result=awaiting_result(interview),
            created_at=interview.created_at,
            email_sent_at=interview.email_sent_at,
            expires_at=interview.expires_at,
            attempts=interview.attempts,
            completed_at=interview.completed_at,
            has_recording=interview.recording_uri is not None,
            questions=list(interview.questions),
            answers=[_answer(item) for item in interview.answers]
            if interview.answers is not None
            else None,
            summary=interview.summary,
            result=interview.result,
        )


def _answer(item: dict[str, Any]) -> InterviewAnswer:
    """What is in the column, read defensively: a row written by an earlier
    release should cost a field, not the page."""
    return InterviewAnswer(
        question=str(item.get("question", "")),
        answer=str(item.get("answer", "")),
        start_ms=item.get("startMs") if isinstance(item.get("startMs"), int) else None,
        end_ms=item.get("endMs") if isinstance(item.get("endMs"), int) else None,
        answered=bool(item.get("answered")),
        score=int(item.get("score") or 0),
        reason=str(item.get("reason", "")),
        quote=item.get("quote") if isinstance(item.get("quote"), str) else None,
    )


class PublicInterviewResponse(BaseModel):
    """What the link's page shows before anything starts."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    state: str
    first_name: str | None
    job_title: str
    company: str | None
    question_count: int
    max_seconds: int

    @classmethod
    def of(cls, view: PublicInterview) -> "PublicInterviewResponse":
        return cls(
            state=view.state,
            first_name=view.first_name,
            job_title=view.job_title,
            company=view.company,
            question_count=view.question_count,
            max_seconds=view.max_seconds,
        )


class StartRequest(BaseModel):
    """Starting is consenting: nothing plays or records until this is sent."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    consent: bool = Field(description="The candidate agreed to an AI interview that is recorded.")


class StartResponse(BaseModel):
    """The attempt's script: what the page says, and when. No key and no
    session: the page connects through `POST /interviews/{token}/call`."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    attempt: int
    questions: list[str]
    max_seconds: int
    # The first thing said, word for word.
    greeting: str
    # Said before the first question: the recording disclosure, and whether
    # now is a good time. Never scored.
    opening: str
    # Said when the questions run out.
    closing: str
    # What to do once a question is answered, by its position in `questions`.
    notes: dict[int, str]
    # The one gentle counter on salary, when there is a budget to hold to.
    negotiation: str | None
    # What Maya may say when the candidate asks about the role: the title and
    # where the work is. Anything else goes to the hiring team.
    role_facts: str
    # Positions in `questions` of the technical ones: each gets one follow-up
    # on the candidate's answer before the next question.
    technical: list[int]

    @classmethod
    def of(cls, started: Started) -> "StartResponse":
        return cls(
            attempt=started.attempt,
            questions=started.questions,
            max_seconds=started.max_seconds,
            greeting=started.greeting,
            opening=started.opening,
            closing=started.closing,
            notes=started.notes,
            negotiation=started.negotiation,
            role_facts=started.role_facts,
            technical=started.technical,
        )


# A browser's WebRTC offer for one audio track and a data channel is a few
# kilobytes; this bounds what is forwarded to OpenAI, not what a real one is.
MAX_OFFER_LENGTH = 20_000


class CallRequest(BaseModel):
    """The page's WebRTC offer, which the server opens the call with."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    sdp: str = Field(min_length=1, max_length=MAX_OFFER_LENGTH)


class CallResponse(BaseModel):
    """OpenAI's answer to the offer: all the page needs to connect."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    answer_sdp: str
