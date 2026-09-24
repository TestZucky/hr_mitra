"""Pre-screening questions for an opening, and how they are written (T39.4).

5 to 10 questions an HR can put to a candidate on a first call — about the role,
how they communicate, and the technical ground the opening covers — written
once per opening from its title, description and requirements. They replace
"What to check" on the candidate page (T39.5).

**Per opening, not per candidate.** Nothing about any candidate is sent: the
questions are the opening's, the same for everybody it screens, which is what
makes them one call per opening rather than one per CV — and what keeps a CV
out of a prompt that has no need of it.

**Stored whole, like the requirements.** `jobs.prescreen_questions` is JSONB
because nothing queries across it; it is read with the opening and shown.
`None` means none have been written yet, which is a real state and not an empty
list: a failed call leaves it there rather than claiming there is nothing to
ask.
"""

import json
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

# The prompt, by name and version. A change is a new file and a new version
# here — never an edit in place.
PROMPT_NAME = "prescreen_questions"
PROMPT_VERSION = "v1"

TITLE_PLACEHOLDER = "{{title}}"
DESCRIPTION_PLACEHOLDER = "{{description}}"
REQUIREMENTS_PLACEHOLDER = "{{requirements}}"

# What the HR asked for: "may be 5-10 good questions". More than ten is a
# questionnaire rather than a call, so an answer that keeps going is cut.
MAX_QUESTIONS = 10

# A guard against a runaway answer, not a style rule: the prompt asks for under
# 40 words, and this is well past that, so a real question is never cut
# mid-sentence — only a model that started writing an essay is.
MAX_QUESTION_LENGTH = 500


class QuestionCategory(StrEnum):
    """Which part of a first call a question belongs to — the three the HR
    named: HR, communication and technical."""

    HR = "HR"
    COMMUNICATION = "COMMUNICATION"
    TECHNICAL = "TECHNICAL"


class Question(BaseModel):
    """One question, and which part of the call it is for."""

    category: QuestionCategory
    text: str = Field(description="The question, as the HR would ask it on the call.")


class PrescreenQuestions(BaseModel):
    """The model's whole answer. A wrapper, because the schema a model is
    constrained to has to be an object rather than a bare list."""

    questions: list[Question]


def render(
    prompt_text: str, *, title: str, description: str, requirements: list[dict[str, Any]] | None
) -> str:
    """Put this opening into the prompt.

    `str.replace`, like the requirements extractor: a job description can carry
    braces of its own. The requirements go in as JSON — the labels and kinds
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
        .replace(DESCRIPTION_PLACEHOLDER, description)
        .replace(REQUIREMENTS_PLACEHOLDER, listed)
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
