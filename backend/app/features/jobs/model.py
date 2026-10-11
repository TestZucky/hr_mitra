from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, Integer, Numeric, SmallInteger, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core import scoring
from app.core.db import Base, Owned, TimestampMixin, allowed_values, uuid7
from app.core.pay import SalaryPeriod

# A pasted job description, or the text read out of an uploaded one. Generous,
# some run for pages, but bounded, since every one of these is read by an
# LLM later and is kept in a row rather than in a file. On the model rather
# than on the schema because both writers need it: the API caps what a caller
# may paste, and `attach_jd` caps what it reads out of a document.
MAX_DESCRIPTION_LENGTH = 20_000

# The strictness bar an opening starts with (T39.2, D17): the match % a
# candidate needs to count as meeting it. Asked for when the opening is created,
# and this is the answer when the HR leaves it alone.
DEFAULT_MIN_MATCH_PERCENT = scoring.DEFAULT_BAR

# The old per-opening call limit's range, for the legacy column's check
# (`Job.ai_call_limit`).
MAX_AI_CALL_LIMIT = 1000

# The biggest hike on a candidate's current salary an opening can say it
# offers. Above this it is a typo, not a policy.
MAX_HIKE_PERCENT = 200


class JobStatus(StrEnum):
    """Where an opening is in its life. A row in `jobs` is a job; work on the
    Redis queue is always a task, never a job.

    What each takes (T36): a DRAFT takes no CVs until it is published; OPEN is
    recruiting, and is what a CV from the jobs list is matched to; HOLD is
    recruiting paused, CVs sent to it directly are taken, but none are matched
    to it; CLOSED takes nothing. Archived is not a status: it is `archived_at`,
    so a restore puts back whichever of these it was.
    """

    DRAFT = "DRAFT"
    OPEN = "OPEN"
    HOLD = "HOLD"
    CLOSED = "CLOSED"


class WorkMode(StrEnum):
    """Where the work is done. Its own field rather than read out of the JD, so
    the interviewer can tell a candidate who asks, in words the HR chose, and
    a remote role is not a place called "Remote"."""

    ONSITE = "ONSITE"
    HYBRID = "HYBRID"
    REMOTE = "REMOTE"


class RequirementsStatus(StrEnum):
    """Whether the requirements have been extracted from the JD yet (T13)."""

    PENDING = "PENDING"
    READY = "READY"
    FAILED = "FAILED"


class Job(Owned, TimestampMixin, Base):
    """An opening the HR is hiring for, created by pasting the job description.

    `Owned` carries `hr_user_id`, which is what every query through `Scope`
    filters on.
    """

    __tablename__ = "jobs"
    __table_args__ = (
        allowed_values("status", JobStatus),
        allowed_values("requirements_status", RequirementsStatus),
        allowed_values("work_mode", WorkMode),
        allowed_values("salary_period", SalaryPeriod),
        # A pay band that runs backwards is a typo, and one the database can
        # catch for every writer, the API, a fix-up script, a future importer.
        # `NULL` on either side makes this unknown rather than false, which is
        # what lets the columns stay nullable below.
        CheckConstraint("salary_max_lpa >= salary_min_lpa", name="salary_range"),
        CheckConstraint("salary_max >= salary_min", name="salary_band_range"),
        CheckConstraint("salary_min >= 0", name="salary_min_not_negative"),
        CheckConstraint("min_match_percent BETWEEN 0 AND 100", name="min_match_percent_range"),
        CheckConstraint(
            f"max_hike_percent BETWEEN 1 AND {MAX_HIKE_PERCENT}", name="max_hike_percent_range"
        ),
        CheckConstraint(
            f"ai_call_limit BETWEEN 1 AND {MAX_AI_CALL_LIMIT}", name="ai_call_limit_range"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)

    title: Mapped[str]
    description: Mapped[str]

    # What the HR types in beside the description. All nullable: the jobs that
    # existed before these columns did genuinely have no answer, and inventing
    # one would make a guess indistinguishable from a fact. The API requires
    # them on the way in, so new rows are complete.
    department: Mapped[str | None]
    location: Mapped[str | None]
    # Null only on openings made before the field existed and not remote.
    work_mode: Mapped[str | None]
    # The country the opening is in, ISO 3166 (`app.core.countries`), and the
    # currency its pay is in (2026-10-07). **The currency follows the country**
    # and is never written on its own (`repository.keep_pay_in_step`). Null on
    # a draft whose JD named no country yet, and on an opening the release
    # before them made: both read as India and rupees.
    country: Mapped[str | None] = mapped_column(String(2))
    currency: Mapped[str | None] = mapped_column(String(3))
    # The country the JD named when it is not one an opening can be in
    # (2026-10-11), any country in `app.core.world`: the draft's form tells
    # the HR we will reach out once it is, and the owner counts it as
    # interest. The opening's own `country` stays one that is offered.
    unoffered_country: Mapped[str | None] = mapped_column(String(2))

    # The pay band as the HR typed it (2026-10-05): whole units of `currency`,
    # per month or per year, so a cook's "₹25,000 a month" is not squeezed
    # into lakhs a year. Null only on openings older than the field
    # (`app.core.pay`).
    salary_min: Mapped[int | None] = mapped_column(Integer)
    salary_max: Mapped[int | None] = mapped_column(Integer)
    salary_period: Mapped[str | None]
    # **Legacy, still written, no longer read.** The band in lakhs per annum,
    # as it was before the period: kept in step with the three above so a
    # rollback to the previous release reads the right band. Null for a band
    # in any currency but rupees, which has no lakhs. Dropped in a
    # later release, once nothing running reads them.
    salary_min_lpa: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    salary_max_lpa: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    # The most the interviewer says this opening offers over a candidate's
    # current salary, in percent (D21). What reaches the candidate's browser
    # instead of the pay band, which stays on the server: a percentage says
    # far less than the budget does. Null: she notes the expectation and
    # does not negotiate.
    max_hike_percent: Mapped[int | None] = mapped_column(SmallInteger)

    # Whether this opening's candidates get the AI phone screen (2026-10-02):
    # some HRs would rather call every candidate themselves. Off, a passing
    # candidate still reaches the telephonic round with no link sent; the HR
    # can still send one by hand.
    ai_calls_enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    # Legacy: a per-opening call limit, taken out on 2026-10-05 and no longer
    # read or written. Kept for a rollback until a later migration drops it.
    ai_call_limit: Mapped[int | None] = mapped_column(SmallInteger)
    # Whether a candidate must be allowed to work in `country` (2026-10-11): a
    # work right, never a nationality, so asking it is fair anywhere. And
    # whether the employer sponsors a visa for one who is not. A candidate
    # living elsewhere is flagged on the screening and asked on the call.
    needs_work_rights: Mapped[bool] = mapped_column(server_default=text("false"))
    sponsors_visa: Mapped[bool] = mapped_column(server_default=text("false"))

    # Free text - "4 to 7 years", "Immediate", "60 days". The structured
    # version a machine can compare against lives in `requirements` (T13).
    experience: Mapped[str | None]
    notice_period: Mapped[str | None]

    # How closely a candidate must match to meet this opening's bar (T39.2,
    # D17). **A filter, never a decision**: changing it re-screens nothing, it
    # only changes which candidates the list shows as meeting it.
    min_match_percent: Mapped[int] = mapped_column(
        SmallInteger, server_default=text(str(DEFAULT_MIN_MATCH_PERCENT))
    )

    # The uploaded job description, if there is one (T09.2b). Separate from
    # `description`, which is the pasted text: a job may have either, both or
    # neither. `jd_storage_uri` is the object's *name* within this
    # environment's bucket, never a `gs://` URI, the bucket is configuration,
    # so keeping it out of the row means moving buckets is not a data migration.
    # `jd_file_name` is what the HR called the file, kept to show them and never
    # used as a path.
    jd_storage_uri: Mapped[str | None]
    jd_file_name: Mapped[str | None]

    # Extracted from the description by T13 and editable by the HR afterwards.
    requirements: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    # What the role is beside what it requires (2026-10-02,
    # `requirements.RoleProfile`): read with the requirements, corrected with
    # them, fixed with them once published. Null until read.
    profile: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    requirements_status: Mapped[str] = mapped_column(server_default=RequirementsStatus.PENDING)

    status: Mapped[str] = mapped_column(server_default=JobStatus.DRAFT)

    # When the HR put this opening away, null while it is in their list.
    #
    # This is what "delete a job" means here. `applications.job_id` is
    # `ON DELETE RESTRICT`, so a real delete would either be refused or take
    # every CV sent to the opening with it; archiving takes the job out of the
    # list and leaves the candidates, the screenings and the files untouched,
    # and `restore` puts it back. Separate from `status` on purpose: closing is
    # something that happened to the hiring, archiving is a decision about the
    # HR's own screen, and either can be true without the other.
    archived_at: Mapped[datetime | None]

    # When the HR confirmed the opening's form (2026-10-05). A draft made from
    # a JD alone (`create_draft`) has none until the HR reviews the form it
    # was read into: until then it counts against no plan and cannot be
    # published. Every other opening was made through the whole form, so the
    # default stamps it, and the previous release's inserts with it.
    reviewed_at: Mapped[datetime | None] = mapped_column(server_default=func.now())
