"""How a completed interview is scored, and what the score decides (D21).

The same split as screening: **the model reads, code decides.** One model call
marks each answer against the question it was for and quotes the answer behind
every mark; this module turns the marks into PASS, UNSURE or FAIL, so the same
marks always mean the same thing and nothing the candidate said can argue with
the rule.
"""

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from app.features.interviews.model import InterviewResult

PROMPT_NAME = "assess_interview"
# v2: the interview travels as its own message (T16.2), not inside the rules.
# v3: technical answers, each with its follow-up, are marked on work the
# candidate did themselves, not on knowing the words.
PROMPT_VERSION = "v3"

# Marks out of ten. A PASS answers everything and averages the pass mark or
# better; a FAIL averages under the fail mark or leaves half the questions
# unanswered; everything between is the HR's to decide.


@dataclass(frozen=True, slots=True)
class Cutoffs:
    pass_average: float
    fail_average: float


def cutoffs(min_match_percent: int) -> Cutoffs:
    """The averages a call passes at and fails under, **from the opening's
    bar** (2026-10-01): strict at 80%, a bit relaxed at 50%, as the HR set it
    for the CVs. 4 + bar / 20 to pass, three below that to fail, so the
    default 60% bar is 7.0 and 4.0, as every call was marked before."""
    pass_average = 4 + max(0, min(100, min_match_percent)) / 20
    return Cutoffs(pass_average=pass_average, fail_average=pass_average - 3)


DEFAULT_CUTOFFS = Cutoffs(pass_average=7.0, fail_average=4.0)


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


def render(prompt_text: str, *, job_title: str, salary_range: str = "not stated") -> str:
    """The rules, with the role filled in. `str.replace`, as everywhere. **The
    interview is not in here**: it goes as its own message, `transcript`."""
    return prompt_text.replace("{{job_title}}", job_title).replace("{{salary_range}}", salary_range)


def transcript(heard: list[Heard]) -> str:
    """The questions and what was said under each, numbered: the `data` the
    model marks, sent apart from the rules so nothing said can be read as one."""
    return "\n\n".join(
        f"Question {number}: {item.question}\nAnswer: {item.answer or '(no answer)'}"
        for number, item in enumerate(heard, start=1)
    )


def result_of(
    assessment: Assessment,
    heard: list[Heard],
    reached: int | None = None,
    bar: Cutoffs = DEFAULT_CUTOFFS,
) -> InterviewResult:
    """PASS, UNSURE or FAIL from the marks. A question the model did not mark,
    or marked as unanswered, scores nothing.

    **A question counts as answered only if its mark quotes the candidate**,
    words that really are in what was transcribed. The model saying so is not
    enough: that is the lever a candidate who talks to the marker, rather than
    answering, would pull.

    `reached` is how many of the questions were put before the call ended,
    all of them when `None`. **A question the call never reached is not the
    candidate's failure**: ten minutes can run out with questions left, and
    counting those as unanswered failed a candidate who answered three of
    seven well. They cannot count as answered either, so such a call is never a
    PASS: it FAILs on the questions that were asked, or is the HR's to decide.
    """
    asked = len(heard)
    reached = asked if reached is None else max(0, min(reached, asked))
    answered = _answered(assessment, heard, reached)
    average = average_of(assessment, heard, reached)
    if reached == asked and len(answered) == asked and average >= bar.pass_average:
        return InterviewResult.PASS
    if reached and (average < bar.fail_average or len(answered) * 2 < reached):
        return InterviewResult.FAIL
    return InterviewResult.UNSURE


def average_of(assessment: Assessment, heard: list[Heard], reached: int | None = None) -> float:
    """The average mark over the questions reached, an unanswered or unquoted
    one counting as nothing: what `result_of` holds against the cutoffs."""
    reached = len(heard) if reached is None else max(0, min(reached, len(heard)))
    answered = _answered(assessment, heard, reached)
    return sum(max(0, min(10, item.score)) for item in answered) / reached if reached else 0.0


def _answered(assessment: Assessment, heard: list[Heard], reached: int) -> list[MarkedAnswer]:
    everything = _said(heard)
    marks = {item.number: item for item in assessment.answers if 1 <= item.number <= reached}
    return [
        marks[number]
        for number in range(1, reached + 1)
        if number in marks and marks[number].answered and _quoted(marks[number], everything)
    ]


def questions_reached(heard: list[dict[str, Any]] | None, question_marks: list[int] | None) -> int:
    """How many questions the call got to: one mark per question the page put,
    or past the last question the candidate was heard answering, whichever is
    further. Both come from the page's tags, so a page that under-reports gains
    nothing better than UNSURE (`result_of`)."""
    heard_under = [item.get("question") for item in heard or []]
    furthest = max((q + 1 for q in heard_under if isinstance(q, int) and q >= 0), default=0)
    return max(len(question_marks or []), furthest)


def stored(assessment: Assessment, heard: list[Heard]) -> list[dict[str, object]]:
    """Each question with what was said and how it was marked, as the page
    shows it. **A quote the candidate never said is dropped**: a reason must
    rest on their words, from anywhere in the interview, since an answer often
    comes while replying to another question."""
    marks = {item.number: item for item in assessment.answers}
    everything = _said(heard)
    rows: list[dict[str, object]] = []
    for number, item in enumerate(heard, start=1):
        mark = marks.get(number)
        quote = mark.quote if mark and _quoted(mark, everything) else None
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


def _said(heard: list[Heard]) -> str:
    return " ".join(item.answer for item in heard)


def _quoted(mark: MarkedAnswer, everything: str) -> bool:
    return bool(mark.quote and mark.quote.strip() and mark.quote.strip() in everything)


def from_the_call(heard: list[dict[str, Any]], asked: list[str]) -> list[Heard]:
    """What the server heard on the call, as answers: every stretch the
    candidate spoke after a question was asked, under that question. Speech
    before the first question (the greeting) is nobody's answer, as in
    `split_by_question`."""
    parts: list[list[dict[str, Any]]] = [[] for _ in asked]
    for item in heard:
        question = item.get("question")
        if isinstance(question, int) and 0 <= question < len(asked) and item.get("text"):
            parts[question].append(item)
    return [
        Heard(
            question=question,
            answer=" ".join(str(part["text"]) for part in items).strip(),
            start_ms=items[0].get("startMs") if items else None,
            end_ms=items[-1].get("endMs") if items else None,
        )
        for question, items in zip(asked, parts, strict=True)
    ]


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
