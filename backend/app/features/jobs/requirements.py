"""What a CV is screened against, and how it is read out of a job description.

`jobs.requirements` is JSONB rather than a table because nothing queries across
it: it is read whole, for one job, by the rule layer (T17.1) and by the screen
the HR corrects it on (T13.3). These models are the shape of what goes in
there, and they are also what the model is constrained to when it answers, one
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
# registers it need the string, and `tasks.py` imports the service to run it,
# a name in that module would make the two import each other.
EXTRACTION_TASK = "extract_job_requirements"

# The prompt behind this, by name and version. The version is stored on every
# screening that used it, so changing the prompt means a new file beside this
# one and a new version here, never an edit in place.
PROMPT_NAME = "extract_requirements"
# v4 (2026-10-02): also the role's profile (responsibilities, education,
# domain, seniority and the rest), which the CV score and the AI phone screen
# read; a degree moves from the requirements to the profile's education.
# v5 (2026-10-03): also what the HR entered on the form (location, work mode,
# experience, notice period), which wins over the description: a JD often
# says no notice period while the form does.
PROMPT_VERSION = "v5"

# None: this is copying a list out of a document, not working anything out, and
# at the provider's default the thinking took 34 s of a 37 s call. Measured on
# the four `testdata/` JDs with the same requirements found either way.
REASONING_EFFORT: ReasoningEffort = "none"

# What the rendered prompt puts the job in place of.
TITLE_PLACEHOLDER = "{{title}}"
DESCRIPTION_PLACEHOLDER = "{{description}}"
FORM_PLACEHOLDER = "{{form}}"

# The opening's fields that are read with the description, and changing one
# reads it again.
FORM_FIELDS = ("location", "work_mode", "experience", "notice_period")

# More than a real opening has, and few enough that a model answering with a
# list rather than a set of requirements does not fill the column. A JD with
# more genuine requirements than this is one the HR should be correcting by
# hand anyway (T13.3).
MAX_REQUIREMENTS = 40

# A label is a line on a screen, and since v2 of the extraction prompt, often a
# whole line of the job description ("Bachelor's degree in Computer Science,
# Information Technology, Engineering, Mathematics or a related field" is 106).
# Long enough that a real one is kept whole, because the label is also what a
# CV is judged against, and a cut one loses the words it ends on. Here rather
# than on the HTTP contract that enforces it because `usable()` has to hold a
# model's answer to it too: a stored label the contract would refuse is a job
# whose requirements cannot be read back.
MAX_LABEL_LENGTH = 160

# How many ways one requirement may be met, a field that is otherwise a list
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

    A `PREFERRED` item never causes a REJECT, it only ever shows up as missing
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


class Seniority(StrEnum):
    JUNIOR = "JUNIOR"
    MID = "MID"
    SENIOR = "SENIOR"
    LEAD = "LEAD"


class EmploymentType(StrEnum):
    FULL_TIME = "FULL_TIME"
    PART_TIME = "PART_TIME"
    CONTRACT = "CONTRACT"
    INTERNSHIP = "INTERNSHIP"


# A role's main duties, as a short list a scenario question and the role match
# are built from: a page of them is a description, not a list.
MAX_RESPONSIBILITIES = 8
MAX_RESPONSIBILITY_LENGTH = 200
MAX_LANGUAGES = 5
# Past a season of notice, a number is a typo.
MAX_NOTICE_DAYS = 180


class RoleProfile(BaseModel):
    """What the role is, beside what it requires (2026-10-02): read by the CV
    score (role match, domain, education, seniority) and the AI phone screen
    (the scenario question, the notice period flag). Every field may be empty:
    a description that does not say leaves it empty, never guessed."""

    responsibilities: list[str] = Field(
        default_factory=list, description="The role's main duties, short, as the JD says them."
    )
    education: str | None = Field(default=None, description="The degree or education asked for.")
    domain: str | None = Field(default=None, description="The industry: FinTech, Healthcare.")
    seniority: Seniority | None = None
    employment_type: EmploymentType | None = None
    experience_max_years: float | None = Field(
        default=None, description="The top of a years range: 7 for 4 to 7 years. Null if none."
    )
    languages: list[str] = Field(default_factory=list, description="Spoken languages asked for.")
    max_notice_days: int | None = Field(
        default=None, description="The longest notice period accepted, in days. Null if not said."
    )


class ExtractedRequirements(BaseModel):
    """The model's whole answer. A wrapper, because the API cannot be
    constrained to a bare list, the schema it takes has to be an object."""

    requirements: list[Requirement]
    profile: RoleProfile = Field(default_factory=RoleProfile)


def render(prompt_text: str, *, title: str, description: str, form: str = "") -> str:
    """Put this job into the prompt: its title, description and `form`
    (`form_details`).

    `str.replace` rather than `str.format`: the prompt is a markdown file full
    of braces in its examples, and a JD the HR pasted can contain them too, so
    formatting it would fail on the content rather than on a mistake anybody
    made.
    """
    return (
        prompt_text.replace(TITLE_PLACEHOLDER, title)
        .replace(FORM_PLACEHOLDER, form)
        .replace(DESCRIPTION_PLACEHOLDER, description)
    )


def form_details(
    *,
    location: str | None,
    work_mode: str | None,
    experience: str | None,
    notice_period: str | None,
) -> str:
    """What the HR entered on the opening's form, one line each, as the
    prompt reads it. A field left empty is said to be, so it reads as saying
    nothing rather than as missing."""
    fields = {
        "Location": location,
        "Work mode": work_mode.replace("_", " ").title() if work_mode else None,
        "Experience": experience,
        "Notice period": notice_period,
    }
    return "\n".join(
        f"{label}: {(value or '').strip() or 'not given'}" for label, value in fields.items()
    )


def usable(extracted: ExtractedRequirements) -> list[dict[str, Any]]:
    """What goes in the column: JSON, with the answer's own noise dropped.

    The client has already validated the shape (`app/core/llm.py`), so what is
    left here is what a valid answer can still get wrong, an item with no
    label is a row in the HR's list with nothing written on it, and a list
    longer than any opening has is an answer that stopped being one.

    The schema says nothing about length, so a model can also write a whole
    sentence where a label goes, "Bachelor's degree in Computer Science,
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


def usable_profile(profile: RoleProfile) -> dict[str, Any]:
    """What goes in `jobs.profile`: trimmed, empty entries dropped, lists and
    numbers held to what a real role has."""
    duties = [text.strip()[:MAX_RESPONSIBILITY_LENGTH] for text in profile.responsibilities]
    languages = [text.strip() for text in profile.languages]
    years = profile.experience_max_years
    notice = profile.max_notice_days
    return {
        "responsibilities": [text for text in duties if text][:MAX_RESPONSIBILITIES],
        "education": (profile.education or "").strip()[:MAX_LABEL_LENGTH] or None,
        "domain": (profile.domain or "").strip()[:MAX_LABEL_LENGTH] or None,
        "seniority": profile.seniority.value if profile.seniority else None,
        "employment_type": profile.employment_type.value if profile.employment_type else None,
        "experience_max_years": years if years is not None and 0 < years <= MAX_YEARS else None,
        "languages": [text for text in languages if text][:MAX_LANGUAGES],
        "max_notice_days": notice
        if notice is not None and 0 <= notice <= MAX_NOTICE_DAYS
        else None,
    }
