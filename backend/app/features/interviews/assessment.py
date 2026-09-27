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
# v2: the interview travels as its own message (T16.2), not inside the rules.
PROMPT_VERSION = "v2"

# Marks out of ten. A PASS answers everything and averages this or better; a
# FAIL averages under the lower one or leaves half the questions unanswered;
# everything between is the HR's to decide.
PASS_AVERAGE = 7.0
FAIL_AVERAGE = 4.0

# How far the candidate's own recording may run past the call it came from,
# for the upload's own delay and a clock that is not the server's.
RECORDING_GRACE_SECONDS = 30

# What share of the candidate's words must also be heard on the call's
# recording. Loose: the call is both voices, mixed, and transcribed apart, so
# the two never agree word for word. A recording made somewhere else agrees
# with the call on almost nothing.
MIN_SHARED_WORDS = 0.5
MIN_WORDS_TO_COMPARE = 8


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


def result_of(assessment: Assessment, heard: list[Heard]) -> InterviewResult:
    """PASS, UNSURE or FAIL from the marks. A question the model did not mark,
    or marked as unanswered, scores nothing.

    **A question counts as answered only if its mark quotes the candidate**,
    words that really are in what was transcribed. The model saying so is not
    enough: that is the lever a candidate who talks to the marker, rather than
    answering, would pull."""
    asked = len(heard)
    everything = _said(heard)
    marks = {item.number: item for item in assessment.answers if 1 <= item.number <= asked}
    answered = [
        marks[number]
        for number in range(1, asked + 1)
        if number in marks and marks[number].answered and _quoted(marks[number], everything)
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


def doubts_about(
    microphone: list[tuple[float, float, str]],
    call: list[tuple[float, float, str]],
    *,
    call_seconds: float,
    max_seconds: int,
) -> str | None:
    """Why the candidate's recording may not be the call, or None.

    **The browser uploads both recordings**, and only the candidate's own is
    marked, so a recording made elsewhere, read answers or a synthetic voice,
    could be scored in place of the call. Two things a real one cannot fail:
    the candidate cannot have spoken for longer than the call lasted, and what
    they said must be heard on the call's recording too, which is the one the
    HR plays. A doubt does not fail anybody; it hands the decision to the HR,
    with the reason.
    """
    spoken_until = max((end for _, end, _ in microphone), default=0.0)
    if spoken_until > min(call_seconds, max_seconds) + RECORDING_GRACE_SECONDS:
        return "The candidate's recording runs longer than the call did."
    theirs = _words(" ".join(text for _, _, text in microphone))
    if len(theirs) < MIN_WORDS_TO_COMPARE:
        return None
    heard_on_call = set(_words(" ".join(text for _, _, text in call)))
    shared = sum(1 for word in theirs if word in heard_on_call) / len(theirs)
    if shared < MIN_SHARED_WORDS:
        return "What was marked is not what can be heard on the call's recording."
    return None


def _words(text: str) -> list[str]:
    """Words long enough to mean something, in lower case, punctuation gone."""
    cleaned = "".join(character.lower() if character.isalnum() else " " for character in text)
    return [word for word in cleaned.split() if len(word) >= 3]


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
