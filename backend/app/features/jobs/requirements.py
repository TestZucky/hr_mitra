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

import re
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.core.countries import COUNTRIES, RUPEE, currency_of, name_of
from app.core.llm import ReasoningEffort
from app.core.pay import MAX_YEARLY_AMOUNT, SalaryPeriod, yearly
from app.core.world import WORLD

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
# v6 (2026-10-05): also the `posting`, the form's details read from the JD
# (title, department, work mode, city, pay), so an opening can start from a
# JD alone and the HR only checks the form: the same one call, not a second.
# v7 (2026-10-07): also the country the work is in and the currency of the
# pay, so an opening can be outside India.
PROMPT_VERSION = "v7"

# None: this is copying a list out of a document, not working anything out, and
# at the provider's default the thinking took 34 s of a 37 s call. Measured on
# the four `testdata/` JDs with the same requirements found either way.
REASONING_EFFORT: ReasoningEffort = "none"

# What the rendered prompt puts the job in place of.
TITLE_PLACEHOLDER = "{{title}}"
DESCRIPTION_PLACEHOLDER = "{{description}}"
FORM_PLACEHOLDER = "{{form}}"

# The opening's form fields the requirements follow: read with the
# description, and written into the requirements in code when one changes
# (`apply_form`).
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


class PostingWorkMode(StrEnum):
    """`jobs.WorkMode`'s values, repeated here so the model's schema does not
    reach into the jobs model."""

    ONSITE = "ONSITE"
    HYBRID = "HYBRID"
    REMOTE = "REMOTE"


class PostingDetails(BaseModel):
    """The opening's form as the JD states it (2026-10-05, v6): what a draft
    made from a JD alone is filled in with, for the HR to check. Every field
    may be empty, and the pay is never guessed."""

    title: str | None = Field(default=None, description="The job title the JD names.")
    department: str | None = Field(default=None, description="The team or function, if said.")
    work_mode: PostingWorkMode | None = None
    city: str | None = Field(default=None, description="The city or town of the work.")
    country: str | None = Field(default=None, description="ISO 3166 alpha-2 code.")
    salary_min: int | None = Field(default=None, description="Whole units per period.")
    salary_max: int | None = Field(default=None, description="Whole units per period.")
    salary_period: SalaryPeriod | None = None
    currency: str | None = Field(default=None, description="ISO 4217 code of the pay.")


class ExtractedRequirements(BaseModel):
    """The model's whole answer. A wrapper, because the API cannot be
    constrained to a bare list, the schema it takes has to be an object."""

    requirements: list[Requirement]
    profile: RoleProfile = Field(default_factory=RoleProfile)
    posting: PostingDetails = Field(default_factory=PostingDetails)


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
    # Only EXPERIENCE carries years, so an entry the model gave years to is
    # one ("2 years driving experience" filed as a SKILL), and is checked as
    # one: the minimum is what rejects a candidate with less.
    kind = RequirementKind.EXPERIENCE if years is not None else item.kind
    return item.model_copy(
        update={
            "kind": kind,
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


def apply_form(
    stored: list[dict[str, Any]],
    profile: dict[str, Any] | None,
    *,
    location: str | None,
    work_mode: str | None,
    experience: str | None,
    notice_period: str | None,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """The requirements and profile with what the HR entered on the form
    written in, **in code, not by reading the JD again** (2026-10-05).

    The form wins over the description: its experience sets the EXPERIENCE
    requirement and the profile's top of the range, its city the LOCATION one
    (none for a remote role), its notice period the longest notice accepted.
    A field left empty, or written in a way this cannot read, says nothing and
    changes nothing. Free and instant, where a second model call per edit was
    neither, and the same form always gives the same requirements.
    """
    kept = [dict(item) for item in stored]
    shaped = dict(profile) if profile is not None else None

    low, high = _years(experience)
    if low == 0:
        # A fresher's opening asks for no experience at all.
        kept = [item for item in kept if not _required_experience(item)]
    elif low is not None:
        kept = _with_experience(kept, low)
    if high is not None and shaped is not None:
        shaped["experience_max_years"] = high

    if work_mode == "REMOTE":
        kept = [item for item in kept if item.get("kind") != RequirementKind.LOCATION]
    else:
        city = _city(location)
        if city:
            kept = _with_location(kept, city)

    days = _notice_days(notice_period)
    if days is not None and shaped is not None:
        shaped["max_notice_days"] = days

    return kept[:MAX_REQUIREMENTS], shaped


_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _years(text: str | None) -> tuple[float | None, float | None]:
    """The form's experience as (minimum, maximum) years: "2-4 years" is
    (2, 4), "3+ years" (3, None), "Up to 4 years" (None, 4), "Fresher"
    (0, 0). (None, None) for anything else."""
    words = (text or "").strip().lower()
    if words == "fresher":
        return 0.0, 0.0
    numbers = [float(n) for n in _NUMBER.findall(words)]
    if not numbers or any(n > MAX_YEARS for n in numbers):
        return None, None
    if words.startswith("up to"):
        return None, numbers[0]
    if len(numbers) == 1 and any(word in words for word in ("+", "more", "least")):
        return numbers[0], None
    if len(numbers) >= 2:
        return min(numbers[:2]), max(numbers[:2])
    return numbers[0], numbers[0]


def _with_experience(stored: list[dict[str, Any]], minimum: float) -> list[dict[str, Any]]:
    """The required EXPERIENCE entry set to `minimum` years, its label's own
    number changed with it ("3 years of professional cooking" becomes "4
    years of ..."); added when the JD asked for none."""
    for item in stored:
        if _required_experience(item):
            item["minimum_years"] = minimum
            item["label"] = _NUMBER.sub(_plain(minimum), str(item.get("label", "")), count=1)
            return stored
    return [
        *stored,
        Requirement(
            kind=RequirementKind.EXPERIENCE,
            label=f"{_plain(minimum)}+ years of experience",
            necessity=Necessity.REQUIRED,
            alternatives=[],
            minimum_years=minimum,
        ).model_dump(mode="json"),
    ]


def _required_experience(item: dict[str, Any]) -> bool:
    return (
        item.get("kind") == RequirementKind.EXPERIENCE
        and item.get("necessity", Necessity.REQUIRED) == Necessity.REQUIRED
    )


def _city(location: str | None) -> str:
    """ "Pune, India" as the form writes it is "Pune"."""
    return (location or "").split(",")[0].strip()


def _with_location(stored: list[dict[str, Any]], city: str) -> list[dict[str, Any]]:
    """The LOCATION entries say `city`. One that already names it is kept with
    what it accepts instead ("willing to relocate to Pune"); one naming
    another place is replaced, since what it accepted was about that place.
    Added when the JD named none."""
    places = [item for item in stored if item.get("kind") == RequirementKind.LOCATION]
    if any(city.lower() in str(item.get("label", "")).lower() for item in places):
        return stored
    others = [item for item in stored if item.get("kind") != RequirementKind.LOCATION]
    necessity = places[0].get("necessity", Necessity.REQUIRED) if places else Necessity.REQUIRED
    return [
        *others,
        Requirement(
            kind=RequirementKind.LOCATION,
            label=city[:MAX_LABEL_LENGTH],
            necessity=Necessity(necessity),
            alternatives=[],
            minimum_years=None,
        ).model_dump(mode="json"),
    ]


def _notice_days(text: str | None) -> int | None:
    """ "Immediate" is 0, "30 days" 30, "2 months" 60; None for anything else."""
    words = (text or "").strip().lower()
    if words.startswith("immediate"):
        return 0
    match = re.search(r"(\d+)\s*(day|week|month)", words)
    if match is None:
        return None
    days = int(match.group(1)) * {"day": 1, "week": 7, "month": 30}[match.group(2)]
    return days if days <= MAX_NOTICE_DAYS else None


def _plain(years: float) -> str:
    """4.0 is "4", 1.5 is "1.5"."""
    return f"{years:g}"


# How long the form's own fields may be, mirroring `jobs/resource.py`.
MAX_POSTING_TITLE = 200
MAX_POSTING_TEXT = 100


def unoffered_country(posting: PostingDetails) -> str | None:
    """The country the JD names when an opening cannot be in it yet
    (2026-10-11), or None: none named, one offered, or not a country."""
    named = (posting.country or "").strip().upper()
    return named if named in WORLD and named not in COUNTRIES else None


def form_from_jd(
    posting: PostingDetails, stored: list[dict[str, Any]], profile: dict[str, Any] | None
) -> dict[str, Any]:
    """The opening's form fields as the JD states them, for a draft made from
    a JD alone (`jobs.service.create_draft`): only what the answer gives, in
    the form's own shapes ("2-4 years", "30 days", "Pune, India"). A field it
    does not give is left out, never filled with a guess."""
    fields: dict[str, Any] = {}
    title = (posting.title or "").strip()[:MAX_POSTING_TITLE]
    if title:
        fields["title"] = title
    department = (posting.department or "").strip()[:MAX_POSTING_TEXT]
    if department:
        fields["department"] = department
    if posting.work_mode is not None:
        fields["work_mode"] = posting.work_mode.value
    # A country not offered is no country: its city and pay are left for the
    # HR rather than filed under India, in rupees.
    named = (posting.country or "").strip().upper()
    country = named if named in COUNTRIES else None
    if country is not None:
        fields["country"] = country
    city = (posting.city or "").strip()
    if city and posting.work_mode != PostingWorkMode.REMOTE and (country or not named):
        # The form writes a place this way: "Pune, India".
        fields["location"] = f"{city}, {name_of(country)}"[:MAX_POSTING_TEXT]
    if country or not named:
        fields.update(_salary(posting, currency_of(country)))
    minimum = next(
        (item.get("minimum_years") for item in stored if _required_experience(item)), None
    )
    experience = _experience_text(minimum, (profile or {}).get("experience_max_years"))
    if experience:
        fields["experience"] = experience
    notice = (profile or {}).get("max_notice_days")
    if isinstance(notice, int):
        fields["notice_period"] = "Immediate" if notice == 0 else f"{notice} days"
    return fields


def _salary(posting: PostingDetails, currency: str) -> dict[str, Any]:
    """The pay band, or nothing: a period with at least a top, in the
    opening's `currency` (a figure in any other is not its band), no end below
    nought, the ends the right way round, and nothing past the cap."""
    low, high, period = posting.salary_min, posting.salary_max, posting.salary_period
    if period is None or high is None:
        return {}
    if (posting.currency or RUPEE).strip().upper() != currency:
        return {}
    low = high if low is None else low
    if low < 0 or high < low or yearly(high, period) > MAX_YEARLY_AMOUNT:
        return {}
    return {"salary_min": low, "salary_max": high, "salary_period": period.value}


def _experience_text(low: Any, high: Any) -> str | None:
    """Years as the form writes them (`experienceText` in the browser):
    "2-4 years", "3+ years", "Up to 4 years", "Fresher", "4 years"."""

    def whole(value: Any) -> int | None:
        return int(value) if isinstance(value, int | float) and value == int(value) else None

    def years(count: int) -> str:
        return f"{count} {'year' if count == 1 else 'years'}"

    low_years, high_years = whole(low), whole(high)
    if low_years is None and high_years is None:
        return None
    if high_years is None:
        return f"{low_years}+ years" if low_years else None
    if high_years == 0:
        return "Fresher"
    if not low_years:
        return f"Up to {years(high_years)}"
    if low_years == high_years:
        return years(low_years)
    return f"{low_years}-{high_years} years"
