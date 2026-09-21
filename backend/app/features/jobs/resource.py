"""The HTTP contract for jobs: what a request may contain, and what comes back."""

from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from pydantic.alias_generators import to_camel

from app.features.jobs.model import Job, JobStatus

# Long enough for any real title or place name, short enough that neither is a
# place to store something else.
MAX_TITLE_LENGTH = 200
MAX_SHORT_TEXT_LENGTH = 100

# A pasted job description. Generous — some run for pages — but bounded, since
# every one of these is read by an LLM later and a request body is not a file
# upload (T09 has one of those).
MAX_DESCRIPTION_LENGTH = 20_000

# 999.99 LPA, the most `numeric(5, 2)` holds. Nobody is hiring above it, and a
# figure that large is a typo worth rejecting rather than storing.
MAX_SALARY_LPA = Decimal("999.99")


class NewJob(BaseModel):
    """`extra="forbid"`: a field nobody reads is a field somebody thinks works.

    No `status` — a job is created as a draft, which is what the form's one
    button says. Publishing it is a change to a job that exists, and belongs
    with the endpoint that makes those.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    title: str = Field(min_length=1, max_length=MAX_TITLE_LENGTH)
    description: str = Field(min_length=1, max_length=MAX_DESCRIPTION_LENGTH)
    department: str = Field(min_length=1, max_length=MAX_SHORT_TEXT_LENGTH)
    location: str = Field(min_length=1, max_length=MAX_SHORT_TEXT_LENGTH)

    # Lakhs per annum, named so on the wire as well as on the column: `18` is
    # meaningless without it. `ge=0` because a negative band is not a band.
    salary_min_lpa: Decimal = Field(ge=0, le=MAX_SALARY_LPA)
    salary_max_lpa: Decimal = Field(ge=0, le=MAX_SALARY_LPA)

    experience: str | None = Field(default=None, max_length=MAX_SHORT_TEXT_LENGTH)
    notice_period: str | None = Field(default=None, max_length=MAX_SHORT_TEXT_LENGTH)

    @field_validator("salary_max_lpa")
    @classmethod
    def _band_runs_forwards(cls, maximum: Decimal, info: ValidationInfo) -> Decimal:
        """The database refuses this too (`ck_jobs_salary_range`). Here as well
        so the caller is told which field is wrong, rather than getting a 500
        from a constraint they cannot see.

        On the field rather than the model, because a validator on the model
        reports against the body as a whole, and "something is wrong somewhere"
        is not what a form needs to highlight an input.
        """
        minimum = info.data.get("salary_min_lpa")
        if minimum is not None and maximum < minimum:
            raise ValueError("must be at least the minimum salary")
        return maximum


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
    salary_min_lpa: Decimal | None
    salary_max_lpa: Decimal | None
    experience: str | None
    notice_period: str | None

    # The name HR uploaded, so a client can say which file is attached.
    # `jd_storage_uri` is deliberately **not** here: the object's name is ours,
    # and publishing it would put the bucket's layout in every response. The
    # file itself comes from `GET /jobs/{id}/jd` (T09.2c).
    jd_file_name: str | None

    status: str
    requirements_status: str

    @classmethod
    def of(cls, job: Job) -> "JobResponse":
        return cls(
            id=job.id,
            title=job.title,
            description=job.description,
            department=job.department,
            location=job.location,
            salary_min_lpa=job.salary_min_lpa,
            salary_max_lpa=job.salary_max_lpa,
            experience=job.experience,
            notice_period=job.notice_period,
            jd_file_name=job.jd_file_name,
            status=job.status,
            requirements_status=job.requirements_status,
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
    needs to know to stop — no total, because counting every row to render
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


class JobChanges(BaseModel):
    """A partial update: whatever the caller sent, and nothing else.

    Every field is optional, so `model_dump(exclude_unset=True)` is what
    separates "leave this alone" from "set this to null" — a distinction a
    default value cannot make, and the whole difference between PATCH and PUT.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=MAX_TITLE_LENGTH)
    description: str | None = Field(default=None, min_length=1, max_length=MAX_DESCRIPTION_LENGTH)
    department: str | None = Field(default=None, min_length=1, max_length=MAX_SHORT_TEXT_LENGTH)
    location: str | None = Field(default=None, min_length=1, max_length=MAX_SHORT_TEXT_LENGTH)
    salary_min_lpa: Decimal | None = Field(default=None, ge=0, le=MAX_SALARY_LPA)
    salary_max_lpa: Decimal | None = Field(default=None, ge=0, le=MAX_SALARY_LPA)
    experience: str | None = Field(default=None, max_length=MAX_SHORT_TEXT_LENGTH)
    notice_period: str | None = Field(default=None, max_length=MAX_SHORT_TEXT_LENGTH)

    # An unknown value here is a typo, and 422 says which field. Whether a
    # *known* one is reachable from where the job is now is a rule, not a
    # spelling mistake, and the service answers that with a 409.
    status: JobStatus | None = None

    def changes(self) -> dict[str, Any]:
        """Only what was actually sent — `None` included, when it was meant."""
        return self.model_dump(exclude_unset=True)
