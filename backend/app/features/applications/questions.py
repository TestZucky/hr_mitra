"""Pre-screening questions for one candidate, and how they are written.

5 to 10 questions an HR can put to a candidate on a first call, about the role,
how they communicate, and the technical ground the opening covers.

**Per candidate, and only when asked for.** Two people applying for the same
job need different first calls, the one whose CV settles the Kafka requirement
and the one whose CV leaves it open, so the questions are written from the CV
and the opening together, leaning on what the screening left unsettled. And
they are written when the HR presses the button rather than for every CV that
arrives: most candidates never reach a first call, and a question nobody reads
is a model call nobody needed.

**Stored whole** on the application, as JSONB, because nothing queries across
it. `None` means none have been written yet, which is a real state and not an
empty list.
"""

import json
from collections.abc import Sequence
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.core.llm import ReasoningEffort

# The prompt, by name and version. A change is a new file and a new version
# here, never an edit in place. v2 is the per-candidate one; v1 wrote the
# same questions for everybody an opening screened. v3 (2026-10-05): the
# technical part is the role's own craft in any industry, a cook's cooking.
PROMPT_NAME = "prescreen_questions"
PROMPT_VERSION = "v3"

# The interview's own technical questions (D21): the same inputs, a prompt of
# its own, because a question read out by a voice agent and answered in a
# minute is not the question an HR reads from a list.
INTERVIEW_PROMPT_NAME = "interview_questions"
# v2 (2026-10-01) is told what earlier attempts of the call asked, so a
# restart asks new questions. v3 (2026-10-01) asks only about the most recent
# company and its projects. v4 (2026-10-02): must-have skills first, the
# unsettled ones before the rest, then one scenario from the responsibilities.
# v5 (2026-10-05): asked in the role's own world, so a home cook is asked
# about cooking and not about projects and tools.
INTERVIEW_PROMPT_VERSION = "v5"

# Low: the HR is waiting on the button, and writing questions is not arithmetic,
# but tailoring them to what a CV leaves open is a little more than copying.
REASONING_EFFORT: ReasoningEffort = "low"

TITLE_PLACEHOLDER = "{{title}}"
DESCRIPTION_PLACEHOLDER = "{{description}}"
REQUIREMENTS_PLACEHOLDER = "{{requirements}}"
UNSETTLED_PLACEHOLDER = "{{unsettled}}"
COUNT_PLACEHOLDER = "{{count}}"
ASKED_PLACEHOLDER = "{{asked}}"
RESPONSIBILITIES_PLACEHOLDER = "{{responsibilities}}"

# What the prompt says when the screening settled everything, or has not run.
NOTHING_UNSETTLED = "nothing: every requirement was settled"

# What the HR asked for: "may be 5-10 good questions". More than ten is a
# questionnaire rather than a call, so an answer that keeps going is cut.
MAX_QUESTIONS = 10

# A guard against a runaway answer, not a style rule: the prompt asks for under
# 40 words, and this is well past that, so a real question is never cut
# mid-sentence, only a model that started writing an essay is.
MAX_QUESTION_LENGTH = 500


class QuestionCategory(StrEnum):
    """Which part of a first call a question belongs to, the three the HR
    named: HR, communication and technical."""

    HR = "HR"
    COMMUNICATION = "COMMUNICATION"
    TECHNICAL = "TECHNICAL"


class Question(BaseModel):
    """One question, and which part of the call it is for."""

    category: QuestionCategory
    text: str = Field(description="The question, as the HR would ask it on the call.")


class InterviewQuestions(BaseModel):
    """The interview prompt's answer: the questions, in the order to ask them.
    All technical, so no category."""

    questions: list[str]


class PrescreenQuestions(BaseModel):
    """The model's whole answer. A wrapper, because the schema a model is
    constrained to has to be an object rather than a bare list."""

    questions: list[Question]


def render(
    prompt_text: str,
    *,
    title: str,
    description: str,
    requirements: list[dict[str, Any]] | None,
    unsettled: list[str],
    count: int = 0,
    asked: Sequence[str] = (),
    responsibilities: Sequence[str] = (),
) -> str:
    """Put the opening, and what this candidate's screening left open, into
    the prompt. **The CV is not in it**, it goes as the message (T16.2).

    `str.replace`, like the requirements extractor: a job description can carry
    braces of its own. The requirements go in as JSON, the labels and kinds
    the HR has already checked, which say what matters about the role more
    exactly than the description's prose.
    """
    listed = json.dumps(
        [
            {
                "kind": item.get("kind"),
                "label": item.get("label"),
                "necessity": item.get("necessity"),
            }
            for item in requirements or []
        ],
        ensure_ascii=False,
    )
    return (
        prompt_text.replace(TITLE_PLACEHOLDER, title)
        .replace(REQUIREMENTS_PLACEHOLDER, listed)
        .replace(UNSETTLED_PLACEHOLDER, ", ".join(unsettled) or NOTHING_UNSETTLED)
        .replace(COUNT_PLACEHOLDER, str(count))
        .replace(ASKED_PLACEHOLDER, json.dumps(list(asked), ensure_ascii=False))
        .replace(RESPONSIBILITIES_PLACEHOLDER, "; ".join(responsibilities) or "none listed")
        # Last, so a description that happens to contain a placeholder's text
        # is left as the HR wrote it rather than filled in.
        .replace(DESCRIPTION_PLACEHOLDER, description)
    )


def usable(answer: PrescreenQuestions) -> list[dict[str, str]]:
    """What goes in the column: each question trimmed, the blank ones dropped,
    and no more than ten. `mode="json"` so the category is stored as its value."""
    kept = []
    for question in answer.questions:
        text = question.text.strip()
        if text:
            kept.append(
                Question(category=question.category, text=text[:MAX_QUESTION_LENGTH]).model_dump(
                    mode="json"
                )
            )
    return kept[:MAX_QUESTIONS]


def spoken(answer: InterviewQuestions, count: int) -> list[str]:
    """The interview's questions: trimmed, the blank ones dropped, the rest cut
    to `count` and to a length a voice can say."""
    kept = [text.strip()[:MAX_QUESTION_LENGTH] for text in answer.questions if text.strip()]
    return kept[:count]


def technical(written: list[dict[str, Any]] | None) -> list[str]:
    """The technical ones of the questions written for the HR, the interview's
    fallback when its own could not be written."""
    return [
        str(item.get("text", "")).strip()
        for item in written or []
        if item.get("category") == QuestionCategory.TECHNICAL and str(item.get("text", "")).strip()
    ]
