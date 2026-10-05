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

from app.features.interviews import script
from app.features.interviews.hearing import ended_because, off_topic_count
from app.features.interviews.model import Interview
from app.features.interviews.service import (
    PublicInterview,
    Started,
    awaiting_result,
    state_of,
)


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
    # Out of 100 (2026-10-02): the question's weight and what the answer
    # earned of it, which the call's score adds up. Null on a call scored on
    # the average. Missing until 2026-10-03, so the page fell back to marks
    # out of 10 that did not add up to the score beside them. Points are to a
    # tenth, 4.5 of 15, since 2026-10-05; whole numbers before that.
    weight: int | None = None
    points: float | None = None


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
    # Camera photos from the calls (2026-09-29), each at
    # `GET .../interview/photos/{index}`. 0 when the camera was off.
    photo_count: int
    # How often the candidate asked about other things (2026-10-01), and
    # whether the call was ended for it, on the fourth.
    off_topic_count: int
    ended_off_topic: bool
    questions: list[str]
    # Null until it has been scored.
    answers: list[InterviewAnswer] | None
    summary: str | None
    # The summary in two parts (2026-10-03), for the page to lay out: the
    # app's own notes (off topic, salary, notice, the score against the bar),
    # and the model's account after them. Null `notes` on a call scored
    # before, whose `narrative` is then the whole summary.
    notes: list[str] | None
    narrative: str | None
    # The model's good signs and things to check before the next round
    # (2026-10-03), each a short phrase. Null on calls scored before.
    highlights: list[str] | None
    follow_ups: list[str] | None
    result: str | None
    # The call's score out of 100, the one the result was decided on. Null
    # until scored, and on a call scored on the older average out of 10.
    score: int | None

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
            photo_count=len(interview.photos or []),
            off_topic_count=off_topic_count(interview.heard),
            ended_off_topic=ended_because(interview.heard) == script.ENDED_OFF_TOPIC,
            questions=list(interview.questions),
            answers=[_answer(item) for item in interview.answers]
            if interview.answers is not None
            else None,
            summary=interview.summary,
            notes=_notes(interview),
            narrative=_narrative(interview),
            highlights=_phrases(interview.highlights),
            follow_ups=_phrases(interview.follow_ups),
            result=interview.result,
            score=interview.score,
        )


def _notes(interview: Interview) -> list[str] | None:
    return _phrases(interview.notes)


def _phrases(column: list[str] | None) -> list[str] | None:
    """A JSONB list of strings, read defensively."""
    if not isinstance(column, list):
        return None
    return [item for item in column if isinstance(item, str) and item]


def _narrative(interview: Interview) -> str | None:
    """The summary after the notes it begins with: the model's own account."""
    summary = interview.summary
    notes = _notes(interview)
    if summary is None or not notes:
        return summary
    opening = " ".join(notes)
    return summary[len(opening) :].strip() if summary.startswith(opening) else summary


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
        weight=item.get("weight") if isinstance(item.get("weight"), int) else None,
        points=_points(item.get("points")),
    )


def _points(value: object) -> float | None:
    """A number, whole on a call scored before 2026-10-05, or nothing."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value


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
    """What the page needs for one attempt: no script (2026-10-01), the
    interviewer's brief stays on the server. No key and no session: the
    page connects through `POST /interviews/{token}/call`."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    attempt: int
    question_count: int
    max_seconds: int

    @classmethod
    def of(cls, started: Started) -> "StartResponse":
        return cls(
            attempt=started.attempt,
            question_count=started.question_count,
            max_seconds=started.max_seconds,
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
