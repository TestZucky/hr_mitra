"""How a completed interview is scored, and what the score decides (D21).

The same split as screening: **the model reads, code decides.** One model call
marks each answer against the question it was for and quotes the answer behind
every mark; this module turns the marks into PASS, UNSURE or FAIL, so the same
marks always mean the same thing and nothing the candidate said can argue with
the rule.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.core import scoring
from app.core.countries import RUPEE
from app.core.pay import MONTHS_IN_A_YEAR, SalaryPeriod, amount_words
from app.features.interviews.hearing import INTERVIEWER, candidate_lines, discloses
from app.features.interviews.model import InterviewResult

PROMPT_NAME = "assess_interview"
# v2: the interview travels as its own message (T16.2), not inside the rules.
# v3: technical answers, each with its follow-up, are marked on work the
# candidate did themselves, not on knowing the words.
# v4 (2026-10-01): the salary numbers come back as numbers, and code compares
# the hike with the opening's cap (`salary_line`); the call no longer does.
# v5 (2026-10-02): the notice period comes back in days, for the flag against
# the opening's longest notice (`service._notice_flag`).
# v6 (2026-10-02): no follow-ups on the call any more; the reason for switching
# and the notice period are marked on a clear answer, as salary is, now that
# they carry points.
# v7 (2026-10-03): the summary is two sentences on their work and why they are
# looking, and the rest comes back as two short lists, good signs and things
# to check, which the result email shows as two boxes.
# v8 (2026-10-05): the work questions in any line of work, and a monthly wage
# ("twenty-five thousand a month") turned into lakhs per annum.
# v9 (2026-10-05): the budget may be a month ("₹25,000 to ₹32,000 a month"),
# and a figure said with no period is read in the budget's period.
# v10 (2026-10-07): the salaries in the opening's currency, as whole units a
# year, so a role abroad is marked in dirhams or dollars, not lakhs.
# v11 (2026-10-11): each salary in the currency the candidate said it in,
# never converted, and their answer on where they live and may work.
PROMPT_VERSION = "v11"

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
    pass_average = (
        scoring.PASS_AT_BAR_ZERO + max(0, min(100, min_match_percent)) / scoring.BAR_POINTS_PER_MARK
    )
    return Cutoffs(pass_average=pass_average, fail_average=pass_average - scoring.REJECT_GAP)


DEFAULT_CUTOFFS = cutoffs(scoring.DEFAULT_BAR)


class MarkedAnswer(BaseModel):
    """The model's mark for one question."""

    number: int = Field(description="The question's number, from 1.")
    answered: bool = Field(description="Whether the candidate actually answered this question.")
    score: int = Field(description="0 to 10: how well the answer addresses the question.")
    reason: str = Field(description="One sentence, for the hiring team.")
    quote: str | None = Field(
        description="The candidate's own words the reason rests on, copied exactly. Null if none."
    )


class Relocation(StrEnum):
    """Their answer on where they live, when the call asked (2026-10-11)."""

    LIVES_THERE = "LIVES_THERE"
    WILL_RELOCATE = "WILL_RELOCATE"
    WILL_NOT_RELOCATE = "WILL_NOT_RELOCATE"


class WorkRights(StrEnum):
    """Their answer on whether they may work in the opening's country."""

    ALLOWED = "ALLOWED"
    NEEDS_VISA = "NEEDS_VISA"


class Assessment(BaseModel):
    """The model's whole answer."""

    answers: list[MarkedAnswer]
    current_salary_yearly: float | None = Field(
        default=None, description="Their current salary, whole units a year, null if not said."
    )
    # The currency each figure was said in, never converted (2026-10-11): an
    # Indian candidate's "twelve lakhs" for a role in dollars is INR. Null is
    # the opening's own.
    current_salary_currency: str | None = Field(
        default=None, description="ISO 4217 code of the current salary, null if not said."
    )
    expected_salary_yearly: float | None = Field(
        default=None, description="The salary they expect, whole units a year, null if not said."
    )
    expected_salary_currency: str | None = Field(
        default=None, description="ISO 4217 code of the expected salary, null if not said."
    )
    relocation: Relocation | None = Field(
        default=None, description="Where they live, if asked and answered; null otherwise."
    )
    work_rights: WorkRights | None = Field(
        default=None, description="Whether they may work there, if asked and answered."
    )
    notice_period_days: int | None = Field(
        default=None, description="Their notice period in days, null if not said."
    )
    summary: str = Field(description="Two sentences for the hiring team. No verdict.")
    highlights: list[str] = Field(
        default_factory=list,
        description="Up to three good signs from the call, each a short phrase.",
    )
    follow_ups: list[str] = Field(
        default_factory=list,
        description="Up to three things to check before the next round, each a short phrase.",
    )


@dataclass(frozen=True, slots=True)
class Heard:
    """What the candidate said under one question, from the transcription."""

    question: str
    answer: str
    start_ms: int | None
    end_ms: int | None


def render(
    prompt_text: str, *, job_title: str, salary_range: str = "not stated", currency: str = RUPEE
) -> str:
    """The rules, with the role filled in. `str.replace`, as everywhere. **The
    interview is not in here**: it goes as its own message, `transcript`."""
    return (
        prompt_text.replace("{{job_title}}", job_title)
        .replace("{{salary_range}}", salary_range)
        .replace("{{currency}}", currency)
    )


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
    weights: list[int] | None = None,
) -> InterviewResult:
    """PASS, UNSURE or FAIL from the marks. A question the model did not mark,
    or marked as unanswered, scores nothing.

    **A question counts as answered only if its mark rests on the candidate's
    words** (`_supported`): a quote that is mostly theirs, or an answer they
    really gave under it. The model saying so over silence is not enough: that
    is the lever a candidate who talks to the marker, rather than answering,
    would pull.

    `reached` is how many of the questions were put before the call ended,
    all of them when `None`. **A question the call never reached is not the
    candidate's failure**: ten minutes can run out with questions left, and
    counting those as unanswered failed a candidate who answered three of
    seven well. They cannot count as answered either, so such a call is never a
    PASS: it FAILs on the questions that were asked, or is the HR's to decide.
    """
    asked = len(heard)
    reached = asked if reached is None else max(0, min(reached, asked))
    if weights is not None:
        return _weighted_result(assessment, heard, reached, bar, weights)
    answered = _answered(assessment, heard, reached)
    average = average_of(assessment, heard, reached)
    if reached == asked and len(answered) == asked and average >= bar.pass_average:
        return InterviewResult.PASS
    if reached and (average < bar.fail_average or len(answered) * 2 < reached):
        return InterviewResult.FAIL
    return InterviewResult.UNSURE


def _weighted_result(
    assessment: Assessment, heard: list[Heard], reached: int, bar: Cutoffs, weights: list[int]
) -> InterviewResult:
    """The same rule out of 100 (2026-10-02): a PASS answers every scored
    question and reaches the pass mark; a FAIL is under the fail mark or
    leaves half the scored questions it reached unanswered. Questions worth
    nothing (notice period, salary) count for neither."""
    scored = [index for index in range(len(heard)) if _weight(weights, index) > 0]
    reached_scored = [index for index in scored if index < reached]
    numbers = {item.number for item in _answered(assessment, heard, reached)}
    answered = [index for index in reached_scored if index + 1 in numbers]
    total = weighted_total(assessment, heard, reached, weights)
    whole = len(reached_scored) == len(scored) and len(answered) == len(scored)
    if whole and total >= bar.pass_average * 10:
        return InterviewResult.PASS
    if reached_scored and (
        total < bar.fail_average * 10 or len(answered) * 2 < len(reached_scored)
    ):
        return InterviewResult.FAIL
    return InterviewResult.UNSURE


def weighted_total(
    assessment: Assessment, heard: list[Heard], reached: int | None, weights: list[int]
) -> int:
    """The call's score out of 100: each question reached earns its weight
    times its mark out of 10, an unanswered or unquoted one nothing, and the
    questions never reached give their points to the ones that were."""
    reached = len(heard) if reached is None else max(0, min(reached, len(heard)))
    marks = {item.number: item for item in _answered(assessment, heard, reached)}
    possible = sum(_weight(weights, index) for index in range(reached))
    if not possible:
        return 0
    earned = sum(
        _weight(weights, index) * max(0, min(10, marks[index + 1].score)) / 10
        for index in range(reached)
        if index + 1 in marks
    )
    return int(100 * earned / possible + 0.5)


def _weight(weights: list[int], index: int) -> int:
    return weights[index] if index < len(weights) else 0


def average_of(assessment: Assessment, heard: list[Heard], reached: int | None = None) -> float:
    """The average mark over the questions reached, an unanswered or
    unsupported one counting as nothing: what `result_of` holds against the cutoffs."""
    reached = len(heard) if reached is None else max(0, min(reached, len(heard)))
    answered = _answered(assessment, heard, reached)
    return sum(max(0, min(10, item.score)) for item in answered) / reached if reached else 0.0


def _answered(assessment: Assessment, heard: list[Heard], reached: int) -> list[MarkedAnswer]:
    everything = _said(heard)
    marks = {item.number: item for item in assessment.answers if 1 <= item.number <= reached}
    return [
        marks[number]
        for number in range(1, reached + 1)
        if number in marks
        and marks[number].answered
        and _supported(marks[number], heard[number - 1], everything)
    ]


def questions_reached(heard: list[dict[str, Any]] | None, question_marks: list[int] | None) -> int:
    """How many questions the call got to: one mark per question the page put,
    or past the last question the candidate was heard answering, whichever is
    further. Both come from the page's tags, so a page that under-reports gains
    nothing better than UNSURE (`result_of`)."""
    heard_under = [item.get("question") for item in heard or []]
    furthest = max((q + 1 for q in heard_under if isinstance(q, int) and q >= 0), default=0)
    return max(len(question_marks or []), furthest)


def stored(
    assessment: Assessment, heard: list[Heard], weights: list[int] | None = None
) -> list[dict[str, object]]:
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
        counts = bool(mark and mark.answered and _supported(mark, item, everything))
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
                # Out of 100 (2026-10-02): the question's weight, and what
                # the answer earned of it. Null on a link scored on the average.
                # To a tenth, not a whole number (2026-10-05): 3/10 of 15 is
                # 4.5, and rounding it showed 4 beside a total that counted 4.5.
                "weight": _weight(weights, number - 1) if weights is not None else None,
                "points": (
                    round(
                        _weight(weights, number - 1)
                        * (max(0, min(10, mark.score)) if mark and counts else 0)
                        / 10,
                        1,
                    )
                    if weights is not None
                    else None
                ),
            }
        )
    return rows


def _said(heard: list[Heard]) -> str:
    return " ".join(item.answer for item in heard)


# How much of a quote must be the candidate's own words (2026-10-03). Exact
# matching failed real answers on transcription slips ("a minority period" for
# "notice period") and on the model tidying a quote, and this is a pre-screen,
# not an exam: most of the quote's words being theirs is evidence enough.
QUOTE_WORDS_NEEDED = 0.7
# With no usable quote, an answer still counts if the candidate actually said
# something of this length under that question: a short factual answer ("about
# thirty days") is often not quoted at all.
MIN_ANSWER_WORDS = 4


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _quoted(mark: MarkedAnswer, everything: str) -> bool:
    """Whether the mark's quote is the candidate's words: the same words in the
    same order once case, punctuation and spacing are ignored, or most of its
    words said somewhere in the interview."""
    quote = _words(mark.quote or "")
    if not quote:
        return False
    said = _words(everything)
    if " ".join(quote) in " ".join(said):
        return True
    vocabulary = set(said)
    return sum(word in vocabulary for word in quote) >= QUOTE_WORDS_NEEDED * len(quote)


def _supported(mark: MarkedAnswer, item: Heard, everything: str) -> bool:
    """Whether a mark rests on something the candidate really said: a quote
    that is theirs, or, with none, an answer of their own under that question.
    The model saying "answered" over silence still counts for nothing."""
    return _quoted(mark, everything) or len(_words(item.answer)) >= MIN_ANSWER_WORDS


def from_the_call(heard: list[dict[str, Any]], asked: list[str]) -> list[Heard]:
    """What the server heard on the call, as answers: every stretch the
    candidate spoke after a question was asked, under that question. Speech
    before the first question (the greeting) is nobody's answer, as in
    `split_by_question`."""
    parts: list[list[dict[str, Any]]] = [[] for _ in asked]
    for item in candidate_lines(heard):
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


# What the interviewer must never say (2026-10-01): she replies by herself now,
# so what she said is checked, and a call where she slipped goes to the HR.
_OUTCOME = re.compile(
    r"\b(you(?:'ve| have)? (?:passed|cleared|failed)|you(?:'re| are) "
    r"(?:selected|hired|rejected|shortlisted)|congratulations)\b",
    re.IGNORECASE,
)
# A figure in any currency an opening can pay in: a sign or a code before it,
# or a unit after it ("₹25,000", "AED 8000", "18 lakhs", "90k dollars").
_CURRENCY_WORDS = (
    r"inr|aed|sar|qar|kwd|omr|bhd|sgd|myr|usd|gbp|cad|aud|nzd|eur|jpy|"
    r"rupees?|dirhams?|riyals?|rials?|dinars?|ringgit|dollars?|pounds?|euros?|yen"
)
_SALARY_FIGURE = re.compile(
    rf"(?:₹|\brs\.?|\$|£|€|¥|\b(?:{_CURRENCY_WORDS})\b)\s?\d"
    rf"|\b\d+(?:[.,]\d+)*\s?k?\s?(?:lpa|lakhs?|lacs?|crores?|{_CURRENCY_WORDS})\b",
    re.IGNORECASE,
)


def interviewer_slips(heard: list[dict[str, Any]] | None) -> list[str]:
    """Why what the interviewer said needs the HR to look, or none: she did
    not say she is an AI and that the call is recorded, said something about
    the outcome, or said a salary figure. A call heard before she replied by
    herself has none of her lines, and nothing to check."""
    said = [str(line.get("text") or "") for line in heard or [] if line.get("role") == INTERVIEWER]
    if not said:
        return []
    slips = []
    if not any(discloses(line) for line in said):
        slips.append("The interviewer did not clearly say she is an AI and the call is recorded.")
    if any(_OUTCOME.search(line) for line in said):
        slips.append("The interviewer said something about the outcome.")
    if any(_SALARY_FIGURE.search(line) for line in said):
        slips.append("The interviewer said a salary figure.")
    return slips


def salary_line(
    assessment: Assessment,
    max_hike_percent: int | None,
    period: str | None = None,
    currency: str = RUPEE,
) -> str | None:
    """The candidate's salary for the HR, and the hike they expect against
    the opening's cap (2026-10-01): worked out here, after the call, rather
    than negotiated on it. None when they gave neither number. In the
    opening's own period and currency: a cook's "₹22,000 a month", not "2.64
    LPA"; a chef in Dubai's "AED 8,000 a month". **A figure said in another
    currency stays in it** (2026-10-11), and two figures in different
    currencies have no hike: nothing here knows the rate."""
    current, expected = assessment.current_salary_yearly, assessment.expected_salary_yearly
    if current is None and expected is None:
        return None
    now = _currency(assessment.current_salary_currency, currency)
    wants = _currency(assessment.expected_salary_currency, currency)
    if current is None or expected is None or current <= 0:
        if expected is not None:
            said = f"expects {_amount(expected, period, wants)}"
        elif current is not None:
            said = f"earns {_amount(current, period, now)}"
        return f"Salary: {said}; the other figure was not given."
    if now != wants:
        return (
            f"Salary: {_amount(current, period, now)} now, expects "
            f"{_amount(expected, period, wants)}."
        )
    hike = round((expected / current - 1) * 100)
    line = (
        f"Salary: {_amount(current, period, now)} now, expects "
        f"{_amount(expected, period, wants)}, a {hike}% hike"
    )
    if max_hike_percent is None:
        return f"{line}."
    within = "within" if hike <= max_hike_percent else "above"
    return f"{line}, {within} this opening's {max_hike_percent}% cap."


def _currency(said: str | None, opening: str) -> str:
    """The code a figure was said in, or the opening's when none, or one that
    is not a code."""
    code = (said or "").strip().upper()
    return code if re.fullmatch(r"[A-Z]{3}", code) else opening


def where_notes(
    assessment: Assessment,
    *,
    country_name: str,
    place: str | None,
    needs_work_rights: bool,
    sponsors_visa: bool,
) -> tuple[list[str], list[str]]:
    """What the call heard on where they live and may work (2026-10-11), as
    things for the HR to check and plain facts. **Not eligible** is a role
    that needs the right to work there, does not sponsor a visa, and a
    candidate who needs one: the HR's to decide, never a PASS."""
    to_check: list[str] = []
    facts: list[str] = []
    where = place or country_name
    if assessment.relocation is Relocation.LIVES_THERE:
        facts.append(f"Location: lives in {where}.")
    elif assessment.relocation is Relocation.WILL_RELOCATE:
        facts.append(f"Location: would relocate to {where}.")
    elif assessment.relocation is Relocation.WILL_NOT_RELOCATE:
        to_check.append(f"Location: would not relocate to {where}.")
    if assessment.work_rights is WorkRights.ALLOWED:
        facts.append(f"Work rights: allowed to work in {country_name}.")
    elif assessment.work_rights is WorkRights.NEEDS_VISA:
        if not needs_work_rights:
            facts.append(f"Work rights: would need a visa to work in {country_name}.")
        elif sponsors_visa:
            facts.append(
                f"Work rights: would need a visa to work in {country_name}, which you sponsor."
            )
        else:
            to_check.append(
                f"Not eligible: would need a visa to work in {country_name}, and this opening "
                "does not sponsor one."
            )
    return to_check, facts


def _amount(yearly: float, period: str | None, currency: str) -> str:
    """A year's salary as the opening states its pay: a month for a role paid
    by the month, a year (in lakhs, for rupees) otherwise."""
    if period == SalaryPeriod.MONTH:
        return amount_words(round(yearly / MONTHS_IN_A_YEAR), period, currency)
    return amount_words(round(yearly), SalaryPeriod.YEAR, currency)
