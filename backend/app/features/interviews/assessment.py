"""How a completed interview is scored, and what the score decides (D21).

The same split as screening: **the model reads, code decides.** One model call
marks each answer against the question it was for and quotes the answer behind
every mark; this module turns the marks into PASS, UNSURE or FAIL, so the same
marks always mean the same thing and nothing the candidate said can argue with
the rule.
"""

from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.features.interviews.model import InterviewResult

PROMPT_NAME = "assess_interview"
PROMPT_VERSION = "v1"

# Marks out of ten. A PASS answers everything and averages this or better; a
# FAIL averages under the lower one or leaves half the questions unanswered;
# everything between is the HR's to decide.
PASS_AVERAGE = 7.0
FAIL_AVERAGE = 4.0


class MarkedAnswer(BaseModel):
    """The model's mark for one question."""

    number: int = Field(description="The question's number, from 1.")
    answered: bool = Field(description="Whether the candidate actually answered this question.")
    score: int = Field(description="0 to 10: how well the answer addresses the question.")
    reason: str = Field(description="One sentence, for the hiring team.")
    quote: str | None = Field(
        description="The candidate's own words the reason rests on, copied exactly. Null if none."
    )


class Assessment(BaseModel):
    """The model's whole answer."""

    answers: list[MarkedAnswer]
    summary: str = Field(description="Two or three sentences for the hiring team. No verdict.")


@dataclass(frozen=True, slots=True)
class Heard:
    """What the candidate said under one question, from the transcription."""

    question: str
    answer: str
    start_ms: int | None
    end_ms: int | None


def render(
    prompt_text: str, *, job_title: str, heard: list[Heard], salary_range: str = "not stated"
) -> str:
    """The questions and answers, numbered, into the prompt. `str.replace`, as
    everywhere: the answers are what a person said and may contain braces."""
    written = "\n\n".join(
        f"Question {number}: {item.question}\nAnswer: {item.answer or '(no answer)'}"
        for number, item in enumerate(heard, start=1)
    )
    return (
        prompt_text.replace("{{job_title}}", job_title)
        .replace("{{salary_range}}", salary_range)
        .replace("{{interview}}", written)
    )


def result_of(assessment: Assessment, asked: int) -> InterviewResult:
    """PASS, UNSURE or FAIL from the marks. A question the model did not mark,
    or marked as unanswered, scores nothing."""
    marks = {item.number: item for item in assessment.answers if 1 <= item.number <= asked}
    answered = [
        marks[number]
        for number in range(1, asked + 1)
        if number in marks and marks[number].answered
    ]
    average = sum(max(0, min(10, item.score)) for item in answered) / asked if asked else 0.0
    if len(answered) == asked and average >= PASS_AVERAGE:
        return InterviewResult.PASS
    if average < FAIL_AVERAGE or len(answered) * 2 < asked:
        return InterviewResult.FAIL
    return InterviewResult.UNSURE


def stored(assessment: Assessment, heard: list[Heard]) -> list[dict[str, object]]:
    """Each question with what was said and how it was marked, as the page
    shows it. **A quote the candidate never said is dropped**: a reason must
    rest on their words — from anywhere in the interview, since an answer often
    comes while replying to another question."""
    marks = {item.number: item for item in assessment.answers}
    everything = " ".join(item.answer for item in heard)
    rows: list[dict[str, object]] = []
    for number, item in enumerate(heard, start=1):
        mark = marks.get(number)
        quote = mark.quote if mark and mark.quote and mark.quote.strip() in everything else None
        rows.append(
            {
                "question": item.question,
                "answer": item.answer,
                "startMs": item.start_ms,
                "endMs": item.end_ms,
                "answered": bool(mark and mark.answered),
                "score": max(0, min(10, mark.score)) if mark else 0,
                "reason": mark.reason if mark else "Not marked.",
                "quote": quote,
            }
        )
    return rows


def split_by_question(
    segments: list[tuple[float, float, str]], marks_ms: list[int], asked: list[str]
) -> list[Heard]:
    """Place each stretch of the candidate's speech under the last question
    asked before it began. Speech before the first question (the greeting) is
    nobody's answer."""
    heard: list[list[tuple[float, float, str]]] = [[] for _ in asked]
    for start, end, text in segments:
        at = start * 1000
        index = max(
            (i for i, mark in enumerate(marks_ms[: len(asked)]) if mark <= at), default=None
        )
        if index is not None:
            heard[index].append((start, end, text))
    return [
        Heard(
            question=question,
            answer=" ".join(text for _, _, text in parts).strip(),
            start_ms=int(parts[0][0] * 1000) if parts else None,
            end_ms=int(parts[-1][1] * 1000) if parts else None,
        )
        for question, parts in zip(asked, heard, strict=True)
    ]
