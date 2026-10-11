"""The HTTP contract for jobs: what a request may contain, and what comes back."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from pydantic.alias_generators import to_camel

from app.core.countries import COUNTRIES, INDIA, currency_of
from app.core.pay import MAX_YEARLY_AMOUNT, SalaryPeriod, yearly
from app.features.jobs.model import (
    DEFAULT_MIN_MATCH_PERCENT,
    MAX_DESCRIPTION_LENGTH,
    MAX_HIKE_PERCENT,
    Job,
    JobStatus,
    WorkMode,
)
from app.features.jobs.requirements import (
    MAX_ALTERNATIVES,
    MAX_LABEL_LENGTH,
    MAX_LANGUAGES,
    MAX_NOTICE_DAYS,
    MAX_REQUIREMENTS,
    MAX_RESPONSIBILITIES,
    MAX_YEARS,
    EmploymentType,
    ExtractedRequirements,
    Necessity,
    Requirement,
    RequirementKind,
    RoleProfile,
    Seniority,
)

# Long enough for any real title or place name, short enough that neither is a
# place to store something else.
MAX_TITLE_LENGTH = 200
MAX_SHORT_TEXT_LENGTH = 100

_TOO_HIGH = "must be at most 99,999,000 a year"


def _offered(country: str) -> str:
    """A country on the list (`app.core.countries`), as its upper-case code."""
    code = country.upper()
    if code not in COUNTRIES:
        raise ValueError("must be a country HR Mitra offers")
    return code


class JobForm(BaseModel):
    """The opening's form: what `POST /jobs` takes beside the description, and
    all `POST /jobs/{id}/review` takes, for a draft that already has one.

    `extra="forbid"`: a field nobody reads is a field somebody thinks works.
    No `status`, a job is created as a draft, which is what the form's one
    button says. Publishing it is a change to a job that exists, and belongs
    with the endpoint that makes those.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    title: str = Field(min_length=1, max_length=MAX_TITLE_LENGTH)
    department: str = Field(min_length=1, max_length=MAX_SHORT_TEXT_LENGTH)
    location: str = Field(min_length=1, max_length=MAX_SHORT_TEXT_LENGTH)
    work_mode: WorkMode
    # Where the opening is, as an ISO 3166 code (2026-10-07). The currency
    # follows it and is not sent. India when left out, as every opening was.
    country: str = INDIA

    # Whole units of the country's currency per month or per year
    # (2026-10-05): a cook's ₹25,000 a month and a developer's ₹18,00,000 a
    # year. The period comes first so the band's checks below can read it.
    # `ge=0`: a negative band is not one.
    salary_period: SalaryPeriod
    salary_min: int = Field(ge=0, le=MAX_YEARLY_AMOUNT)
    salary_max: int = Field(ge=0, le=MAX_YEARLY_AMOUNT)

    experience: str | None = Field(default=None, max_length=MAX_SHORT_TEXT_LENGTH)
    notice_period: str | None = Field(default=None, max_length=MAX_SHORT_TEXT_LENGTH)

    # How closely candidates must match to meet this opening's bar (T39.2,
    # D17). Asked on the form, and 60 when the caller leaves it out.
    min_match_percent: int = Field(default=DEFAULT_MIN_MATCH_PERCENT, ge=0, le=100)

    # The most the interviewer says this opening offers over a candidate's
    # current salary. Left out: no negotiation on the call.
    max_hike_percent: int | None = Field(default=None, ge=1, le=MAX_HIKE_PERCENT)
    # The AI phone screen for this opening (2026-10-02): on unless the HR
    # says otherwise.
    ai_calls_enabled: bool = True
    # Candidates must be allowed to work in `country`, and whether the
    # employer sponsors a visa for one who is not (2026-10-11).
    needs_work_rights: bool = False
    sponsors_visa: bool = False

    @field_validator("country")
    @classmethod
    def _a_country_offered(cls, country: str) -> str:
        return _offered(country)

    @field_validator("salary_max")
    @classmethod
    def _band_runs_forwards(cls, maximum: int, info: ValidationInfo) -> int:
        """The database refuses this too (`ck_jobs_salary_range`). Here as well
        so the caller is told which field is wrong, rather than getting a 500
        from a constraint they cannot see.

        On the field rather than the model, because a validator on the model
        reports against the body as a whole, and "something is wrong somewhere"
        is not what a form needs to highlight an input.
        """
        minimum = info.data.get("salary_min")
        if minimum is not None and maximum < minimum:
            raise ValueError("must be at least the minimum salary")
        period = info.data.get("salary_period")
        if period is not None and yearly(maximum, period) > MAX_YEARLY_AMOUNT:
            raise ValueError(_TOO_HIGH)
        return maximum

    def fields(self) -> dict[str, Any]:
        """The form as the job's own fields, for `review`."""
        return self.model_dump(by_alias=False)


class NewJob(JobForm):
    """An opening made through the whole form at once (and Duplicate)."""

    # **Optional, because the JD can arrive as a file instead** (T09.2b). The
    # form offers pasting the text *or* attaching a document, and one of them
    # is a second request, so this endpoint cannot be the place that insists
    # on there being either. What fills an empty description is `attach_jd`,
    # which reads the file's text into it; an opening with neither simply has
    # no requirements to extract, which `requirements_status` already says.
    description: str = Field(default="", max_length=MAX_DESCRIPTION_LENGTH)


class JobResponse(BaseModel):
    """What a job looks like to a client.

    Built from the model by hand rather than from its columns: that is what
    keeps a column rename from becoming an API change, and what stops a column
    added later from publishing itself.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    title: str
    description: str
    department: str | None
    location: str | None
    work_mode: str | None
    # Never null: an opening with no country yet is in India, paid in rupees.
    country: str
    currency: str
    # The country the JD named when no opening can be in it yet (2026-10-11).
    unoffered_country: str | None
    # Whole units of `currency` per `salary_period`; all three null on an
    # opening older than the period.
    salary_min: int | None
    salary_max: int | None
    salary_period: str | None
    experience: str | None
    notice_period: str | None
    min_match_percent: int
    max_hike_percent: int | None
    ai_calls_enabled: bool
    needs_work_rights: bool
    sponsors_visa: bool

    # The name HR uploaded, so a client can say which file is attached.
    # `jd_storage_uri` is deliberately **not** here: the object's name is ours,
    # and publishing it would put the bucket's layout in every response. The
    # file itself comes from `GET /jobs/{id}/jd` (T09.2c).
    jd_file_name: str | None

    status: str
    requirements_status: str
    # When the HR checked and saved the form, or null for a draft made from a
    # JD alone whose form is still waiting for them (2026-10-05).
    reviewed_at: datetime | None
    # When the HR put this opening away, or null while it is in their list. The
    # moment rather than a boolean: a client showing "Archived" can say when,
    # and the one question somebody asks about an opening that is not in the
    # list is when it left it.
    archived_at: datetime | None

    @classmethod
    def of(cls, job: Job) -> "JobResponse":
        return cls(
            id=job.id,
            title=job.title,
            description=job.description,
            department=job.department,
            location=job.location,
            work_mode=job.work_mode,
            country=job.country or INDIA,
            currency=job.currency or currency_of(job.country),
            unoffered_country=job.unoffered_country,
            salary_min=job.salary_min,
            salary_max=job.salary_max,
            salary_period=job.salary_period,
            experience=job.experience,
            notice_period=job.notice_period,
            min_match_percent=job.min_match_percent,
            max_hike_percent=job.max_hike_percent,
            ai_calls_enabled=job.ai_calls_enabled,
            needs_work_rights=job.needs_work_rights,
            sponsors_visa=job.sponsors_visa,
            jd_file_name=job.jd_file_name,
            status=job.status,
            requirements_status=job.requirements_status,
            reviewed_at=job.reviewed_at,
            archived_at=job.archived_at,
        )


# A page nobody asked to size. Twenty fills a screen; the ceiling is what stops
# `?limit=100000` from being a way to ask the database for everything at once.
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

# Long enough for a job title, and bounded for the same reason every other
# string here is.
MAX_SEARCH_LENGTH = MAX_TITLE_LENGTH


class JobPage(BaseModel):
    """One page of jobs, and how to ask for the next.

    `nextCursor` is null on the last page, which is the only thing a client
    needs to know to stop, no total, because counting every row to render
    twenty is work nobody reads.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    items: list[JobResponse]
    next_cursor: UUID | None


class JdDownload(BaseModel):
    """Where to fetch a job description from, and what to save it as.

    The URL rather than the bytes: it is signed and short-lived, so the file
    comes straight from storage instead of through this instance, and a slow
    phone on a train is not holding an API worker open for the whole download.

    A 302 to the same URL was the alternative and would make `<a href>` work with
    no code at all. This is JSON because the endpoint writes an audit row: a
    browser or extension that prefetches links would otherwise record downloads
    nobody performed, and a trail with invented entries in it is worse than none.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    url: str
    file_name: str | None


class RequirementBody(BaseModel):
    """One requirement, on the wire.

    Spelled out here rather than reusing the extractor's own `Requirement`
    because the two are different contracts that happen to agree today: that
    one is the schema the model is constrained to, this one is what a client
    may send, in the camel case every other endpoint uses. What keeps them
    honest is `RequirementsCorrection.extracted()` below, which puts a
    correction through the extractor's schema before it is stored, so a
    handwritten list and a model's answer end up as the same thing.

    The lengths are the boundary's job: a label is a line on a screen, and the
    schema has nothing to say about how long a line may be.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    kind: RequirementKind
    label: str = Field(min_length=1, max_length=MAX_LABEL_LENGTH)
    necessity: Necessity
    # Defaulted, unlike the extractor's copy: a model answering must say what
    # it found for every field, but a person editing one line of a list should
    # not have to send `"minimumYears": null` with it.
    alternatives: list[str] = Field(default_factory=list, max_length=MAX_ALTERNATIVES)
    minimum_years: float | None = Field(default=None, ge=0, le=MAX_YEARS)

    @field_validator("alternatives")
    @classmethod
    def _each_one_is_written_on(cls, alternatives: list[str]) -> list[str]:
        """A blank alternative is an empty button in the HR's list, and, once
        T17.2 reads them, one more thing to ask the model about that says
        nothing."""
        for alternative in alternatives:
            if not alternative.strip():
                raise ValueError("must not be blank")
            if len(alternative) > MAX_LABEL_LENGTH:
                raise ValueError(f"must be at most {MAX_LABEL_LENGTH} characters")
        return alternatives

    @classmethod
    def of(cls, stored: dict[str, Any]) -> "RequirementBody":
        """One item as it was stored. Only ever `usable()` output, which is
        this shape with the enums as their values."""
        return cls.model_validate(stored)


class RoleProfileBody(BaseModel):
    """What the role is beside what it requires (`requirements.RoleProfile`)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    responsibilities: list[str] = Field(default_factory=list, max_length=MAX_RESPONSIBILITIES)
    education: str | None = Field(default=None, max_length=MAX_LABEL_LENGTH)
    domain: str | None = Field(default=None, max_length=MAX_LABEL_LENGTH)
    seniority: Seniority | None = None
    employment_type: EmploymentType | None = None
    experience_max_years: float | None = Field(default=None, gt=0, le=MAX_YEARS)
    languages: list[str] = Field(default_factory=list, max_length=MAX_LANGUAGES)
    max_notice_days: int | None = Field(default=None, ge=0, le=MAX_NOTICE_DAYS)


class RequirementsCorrection(BaseModel):
    """The requirements as the HR says they should be.

    The whole list, because that is what the screen edits and what `PUT`
    means: sending it twice leaves the same job. An empty list is a real
    answer, an opening that asks for nothing in particular, and not the same
    as never having looked.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    requirements: list[RequirementBody] = Field(max_length=MAX_REQUIREMENTS)
    # The role's profile as the HR corrected it (2026-10-02); left out, the
    # one read from the JD stays.
    profile: RoleProfileBody | None = None

    def role_profile(self) -> RoleProfile | None:
        return (
            None if self.profile is None else RoleProfile.model_validate(self.profile.model_dump())
        )

    def extracted(self) -> ExtractedRequirements:
        """The same shape a model's answer arrives in, so both go through one
        funnel into the column."""
        return ExtractedRequirements(
            requirements=[
                Requirement.model_validate(item.model_dump()) for item in self.requirements
            ]
        )


class RequirementsResponse(BaseModel):
    """What a job asks of a candidate, and whether anybody has read it yet.

    `status` travels with the list because the two are only meaningful
    together: an empty list under READY is an opening with no requirements,
    the same list under FAILED is one nobody could read, and under PENDING it
    is one nobody has read *yet*. A client showing the list alone cannot tell
    those apart.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    status: str
    requirements: list[RequirementBody]
    # Null until the description has been read.
    profile: RoleProfileBody | None

    @classmethod
    def of(cls, job: Job) -> "RequirementsResponse":
        return cls(
            status=job.requirements_status,
            requirements=[RequirementBody.of(item) for item in job.requirements or []],
            profile=None if job.profile is None else RoleProfileBody.model_validate(job.profile),
        )


class JobChanges(BaseModel):
    """A partial update: whatever the caller sent, and nothing else.

    Every field is optional, so `model_dump(exclude_unset=True)` is what
    separates "leave this alone" from "set this to null", a distinction a
    default value cannot make, and the whole difference between PATCH and PUT.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=MAX_TITLE_LENGTH)
    description: str | None = Field(default=None, min_length=1, max_length=MAX_DESCRIPTION_LENGTH)
    department: str | None = Field(default=None, min_length=1, max_length=MAX_SHORT_TEXT_LENGTH)
    location: str | None = Field(default=None, min_length=1, max_length=MAX_SHORT_TEXT_LENGTH)
    work_mode: WorkMode | None = None
    country: str | None = None
    salary_period: SalaryPeriod | None = None
    salary_min: int | None = Field(default=None, ge=0, le=MAX_YEARLY_AMOUNT)
    salary_max: int | None = Field(default=None, ge=0, le=MAX_YEARLY_AMOUNT)
    experience: str | None = Field(default=None, max_length=MAX_SHORT_TEXT_LENGTH)
    notice_period: str | None = Field(default=None, max_length=MAX_SHORT_TEXT_LENGTH)
    min_match_percent: int | None = Field(default=None, ge=0, le=100)
    # Null is allowed here: it turns the negotiation off.
    max_hike_percent: int | None = Field(default=None, ge=1, le=MAX_HIKE_PERCENT)
    # Editable once published: whether a call happens judges nobody. Null is
    # a 422.
    ai_calls_enabled: bool | None = None
    needs_work_rights: bool | None = None
    sponsors_visa: bool | None = None

    # An unknown value here is a typo, and 422 says which field. Whether a
    # *known* one is reachable from where the job is now is a rule, not a
    # spelling mistake, and the service answers that with a 409.
    status: JobStatus | None = None

    @field_validator("min_match_percent")
    @classmethod
    def _a_bar_is_a_number(cls, value: int | None) -> int:
        """Every opening has a bar, so an explicit null is a 422 naming the
        field rather than a 500 from the NOT NULL behind it. Runs only when
        the field was sent: leaving it out still means "leave it alone"."""
        if value is None:
            raise ValueError("must be a number from 0 to 100")
        return value

    @field_validator("ai_calls_enabled", "needs_work_rights", "sponsors_visa")
    @classmethod
    def _calls_on_or_off(cls, value: bool | None) -> bool:
        if value is None:
            raise ValueError("must be true or false")
        return value

    @field_validator("work_mode")
    @classmethod
    def _a_mode_once_set(cls, value: WorkMode | None) -> WorkMode:
        """Like the bar: an explicit null is a 422, not a way back to "not
        said". Only the openings made before the field have none."""
        if value is None:
            raise ValueError("must be ONSITE, HYBRID or REMOTE")
        return value

    @field_validator("country")
    @classmethod
    def _a_country_once_set(cls, country: str | None) -> str:
        if country is None:
            raise ValueError("must be a country HR Mitra offers")
        return _offered(country)

    def changes(self) -> dict[str, Any]:
        """Only what was actually sent, `None` included, when it was meant."""
        return self.model_dump(exclude_unset=True)
