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

# What the worker's side of this is called on the queue (`tasks.py`). Here
# rather than there because both the service that queues it and the worker that
# registers it need the string, and `tasks.py` imports the service to run it —
# a name in that module would make the two import each other.
EXTRACTION_TASK = "extract_job_requirements"

# The prompt behind this, by name and version. The version is stored on every
# screening that used it, so changing the prompt means a new file beside this
# one and a new version here — never an edit in place.
PROMPT_NAME = "extract_requirements"
PROMPT_VERSION = "v1"

# What the rendered prompt puts the job in place of.
TITLE_PLACEHOLDER = "{{title}}"
DESCRIPTION_PLACEHOLDER = "{{description}}"

# More than a real opening has, and few enough that a model answering with a
# list rather than a set of requirements does not fill the column. A JD with
# more genuine requirements than this is one the HR should be correcting by
# hand anyway (T13.3).
MAX_REQUIREMENTS = 40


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
    """
    kept = [item for item in extracted.requirements if item.label.strip()]
    # `mode="json"` so the enums go in as their values: the column is JSONB and
    # what comes back out of it has to be readable by anything, not only by
    # code holding these classes.
    return [item.model_dump(mode="json") for item in kept[:MAX_REQUIREMENTS]]
