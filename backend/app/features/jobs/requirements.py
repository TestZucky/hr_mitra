"""What a CV is screened against, and how it is read out of a job description.

`jobs.requirements` is JSONB rather than a table because nothing queries across
it: it is read whole, for one job, by the rule layer (T17.1) and by the screen
the HR corrects it on (T13.3). These models are the shape of what goes in
there, and they are also what the model is constrained to when it answers — one
declaration, so a requirement the extractor can produce is a requirement the
rest of the product can read.

**Four kinds, because T17.1 has four deterministic checks**: years of
experience, location, named certifications and explicit skills. Anything the
rules cannot settle from those goes to the model with the CV (T17.2), and
inventing a fifth kind here would be inventing a check nobody wrote.
"""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.core.llm import ReasoningEffort

# What the worker's side of this is called on the queue (`tasks.py`). Here
# rather than there because both the service that queues it and the worker that
# registers it need the string, and `tasks.py` imports the service to run it —
# a name in that module would make the two import each other.
EXTRACTION_TASK = "extract_job_requirements"

# The prompt behind this, by name and version. The version is stored on every
# screening that used it, so changing the prompt means a new file beside this
# one and a new version here — never an edit in place.
PROMPT_NAME = "extract_requirements"
PROMPT_VERSION = "v3"

# None: this is copying a list out of a document, not working anything out, and
# at the provider's default the thinking took 34 s of a 37 s call. Measured on
# the four `testdata/` JDs with the same requirements found either way.
REASONING_EFFORT: ReasoningEffort = "none"

# What the rendered prompt puts the job in place of.
TITLE_PLACEHOLDER = "{{title}}"
DESCRIPTION_PLACEHOLDER = "{{description}}"

# More than a real opening has, and few enough that a model answering with a
# list rather than a set of requirements does not fill the column. A JD with
# more genuine requirements than this is one the HR should be correcting by
# hand anyway (T13.3).
MAX_REQUIREMENTS = 40

# A label is a line on a screen — and since v2 of the extraction prompt, often a
# whole line of the job description ("Bachelor's degree in Computer Science,
# Information Technology, Engineering, Mathematics or a related field" is 106).
# Long enough that a real one is kept whole, because the label is also what a
# CV is judged against, and a cut one loses the words it ends on. Here rather
# than on the HTTP contract that enforces it because `usable()` has to hold a
# model's answer to it too: a stored label the contract would refuse is a job
# whose requirements cannot be read back.
MAX_LABEL_LENGTH = 160

# How many ways one requirement may be met — a field that is otherwise a list
# somebody could send a thousand of.
MAX_ALTERNATIVES = 10

# A working life, not a career: anything past this is a typo, and the column is
# read by T17.1 as a number of years a candidate must have.
MAX_YEARS = 60.0


class RequirementKind(StrEnum):
    """Which of T17.1's checks decides this one."""

    SKILL = "SKILL"
    EXPERIENCE = "EXPERIENCE"
    LOCATION = "LOCATION"
    CERTIFICATION = "CERTIFICATION"


class Necessity(StrEnum):
    """Whether missing this can reject a candidate.

    A `PREFERRED` item never causes a REJECT — it only ever shows up as missing
    (T17), which is the difference between "no AWS" being a note and being a
    refusal.
    """

    REQUIRED = "REQUIRED"
    PREFERRED = "PREFERRED"


class Requirement(BaseModel):
    """One thing the opening asks for.

    Every field is required with no default, including the ones that are
    usually empty: the model is constrained to this schema when it answers, and
    a field it may omit is a field that arrives missing from half the answers
    and has to be defaulted somewhere else as well.
    """

    kind: RequirementKind
    label: str = Field(description="What the HR reads: Python, Pune, FastAPI, Flask or Django.")
    necessity: Necessity
    alternatives: list[str] = Field(
        description="Any one of these satisfies the requirement. Empty for an ordinary one."
    )
    minimum_years: float | None = Field(
        description="Years of experience asked for. Null for every kind but EXPERIENCE."
    )


class ExtractedRequirements(BaseModel):
    """The model's whole answer. A wrapper, because the API cannot be
    constrained to a bare list — the schema it takes has to be an object."""

    requirements: list[Requirement]


def render(prompt_text: str, *, title: str, description: str) -> str:
    """Put this job into the prompt.

    `str.replace` rather than `str.format`: the prompt is a markdown file full
    of braces in its examples, and a JD the HR pasted can contain them too — so
    formatting it would fail on the content rather than on a mistake anybody
    made.
    """
    return prompt_text.replace(TITLE_PLACEHOLDER, title).replace(
        DESCRIPTION_PLACEHOLDER, description
    )


def usable(extracted: ExtractedRequirements) -> list[dict[str, Any]]:
    """What goes in the column: JSON, with the answer's own noise dropped.

    The client has already validated the shape (`app/core/llm.py`), so what is
    left here is what a valid answer can still get wrong — an item with no
    label is a row in the HR's list with nothing written on it, and a list
    longer than any opening has is an answer that stopped being one.

    The schema says nothing about length, so a model can also write a whole
    sentence where a label goes — "Bachelor's degree in Computer Science,
    Information Technology, …". That is still a real requirement, so it is
    shortened rather than dropped: the HR sees it and can reword it, where a
    missing degree would go unnoticed.
    """
    kept = [_bounded(item) for item in extracted.requirements if item.label.strip()]
    # `mode="json"` so the enums go in as their values: the column is JSONB and
    # what comes back out of it has to be readable by anything, not only by
    # code holding these classes.
    return [item.model_dump(mode="json") for item in kept[:MAX_REQUIREMENTS]]


def _bounded(item: Requirement) -> Requirement:
    """This item inside the limits the HTTP contract reads it back with."""
    alternatives = [_shortened(a) for a in item.alternatives if a.strip()]
    years = item.minimum_years
    return item.model_copy(
        update={
            "label": _shortened(item.label),
            "alternatives": alternatives[:MAX_ALTERNATIVES],
            "minimum_years": years if years is None or 0 <= years <= MAX_YEARS else None,
        }
    )


def _shortened(text: str) -> str:
    """At most `MAX_LABEL_LENGTH` characters, cut at a word where there is one."""
    text = text.strip()
    if len(text) <= MAX_LABEL_LENGTH:
        return text
    cut = text[: MAX_LABEL_LENGTH - 1]
    if " " in cut:
        cut = cut[: cut.rindex(" ")]
    return cut.rstrip(" ,;") + "…"
