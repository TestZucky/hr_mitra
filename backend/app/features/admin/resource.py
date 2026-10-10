"""The `/admin` HTTP contract. Counts only: no field here is read out of a CV."""

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.core.queue import QueueDepth
from app.core.world import WORLD
from app.features.admin.service import HrRow, Overview, QueueNow, TaskRow
from app.features.applications.screening import SCREENING_TASK
from app.features.cv_screenings.model import ScreeningDecision
from app.features.jobs.model import JobStatus
from app.features.jobs.requirements import EXTRACTION_TASK
from app.features.retention.tasks import PURGE_TASK
from app.features.task_runs.model import TaskState


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class HrUserCounts(_Camel):
    total: int
    verified: int
    new_last_7_days: int
    new_last_30_days: int


class OpeningCounts(_Camel):
    total: int
    # Every status, zero included, so a client never has to guess one is missing.
    by_status: dict[JobStatus, int]
    # Archived is on top of a status (T36), so these are also in `by_status`.
    archived: int


class DayCount(_Camel):
    # A UTC date.
    day: date
    count: int


class CvCounts(_Camel):
    total: int
    new_last_7_days: int
    new_last_30_days: int
    # Could not be screened, as things stand now.
    failed: int
    # The last 30 days, oldest first, empty days included.
    per_day: list[DayCount]


class WaitingCountryCounts(_Camel):
    """A country no opening can be in yet, and the interest in it."""

    code: str
    name: str
    hr_users: int
    jds: int


class AdminOverview(_Camel):
    """`GET /admin/overview`: the whole product in one response."""

    hr_users: HrUserCounts
    openings: OpeningCounts
    cvs: CvCounts
    # The latest screening of each CV, every decision, zero included.
    screenings: dict[ScreeningDecision, int]
    # Countries not offered yet that HRs signed up from or JDs named
    # (2026-10-11), the most asked for first.
    waiting_countries: list[WaitingCountryCounts]

    @classmethod
    def of(cls, overview: Overview) -> "AdminOverview":
        signups, openings, uploads = overview.signups, overview.openings, overview.uploads
        return cls(
            hr_users=HrUserCounts(
                total=signups.total,
                verified=signups.verified,
                new_last_7_days=signups.last_7_days,
                new_last_30_days=signups.last_30_days,
            ),
            openings=OpeningCounts(
                total=openings.total, by_status=openings.by_status, archived=openings.archived
            ),
            cvs=CvCounts(
                total=uploads.total,
                new_last_7_days=uploads.last_7_days,
                new_last_30_days=uploads.last_30_days,
                failed=uploads.failed,
                per_day=[DayCount(day=day, count=count) for day, count in uploads.per_day],
            ),
            screenings=overview.decisions,
            waiting_countries=[
                WaitingCountryCounts(
                    code=country.code,
                    name=WORLD.get(country.code, country.code),
                    hr_users=country.hr_users,
                    jds=country.jds,
                )
                for country in overview.waiting
            ],
        )


# The same page sizes every list in the product uses.
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


class HrUserRow(_Camel):
    """One HR in the owner's table. Their address and their counts, not their
    name, their company, or anything of their candidates'."""

    id: UUID
    email: str
    signed_up_at: datetime
    verified: bool
    # Where they are (2026-10-11): an HR outside the offered countries is
    # one to email once theirs is.
    country: str
    openings: int
    cvs: int
    # Null for an HR who has done nothing the audit trail records.
    last_active_at: datetime | None

    @classmethod
    def of(cls, row: HrRow) -> "HrUserRow":
        return cls(
            id=row.account.hr_user_id,
            email=row.account.email,
            signed_up_at=row.account.signed_up_at,
            verified=row.account.verified,
            country=row.account.country,
            openings=row.openings,
            cvs=row.cvs,
            last_active_at=row.last_active_at,
        )


class HrUserPage(_Camel):
    """One page of HRs, newest first. `nextCursor` is null on the last page."""

    items: list[HrUserRow]
    next_cursor: UUID | None


class QueueTask(StrEnum):
    """The tasks the worker runs, by the names they are sent under."""

    SCREENING = SCREENING_TASK
    REQUIREMENTS = EXTRACTION_TASK
    PURGE = PURGE_TASK


class QueueCounts(_Camel):
    # Not yet handed to a worker; null when Redis cannot say.
    waiting: int | None
    # Handed to a worker and not acknowledged: running, or held by one that died.
    running: int
    scheduled_retries: int

    @classmethod
    def of(cls, depth: QueueDepth) -> "QueueCounts":
        return cls(
            waiting=depth.waiting, running=depth.held, scheduled_retries=depth.scheduled_retries
        )


class TaskOutcomes(_Camel):
    task: str
    succeeded: int
    failed: int
    # Needed more than one attempt, however it ended.
    retried: int


class QueueNowResponse(_Camel):
    """`GET /admin/queue/now`: this moment, and the last 24 hours per task."""

    now: QueueCounts
    last_24_hours: list[TaskOutcomes]

    @classmethod
    def of(cls, state: QueueNow) -> "QueueNowResponse":
        return cls(
            now=QueueCounts.of(state.depth),
            last_24_hours=[
                TaskOutcomes(
                    task=o.task_name, succeeded=o.succeeded, failed=o.failed, retried=o.retried
                )
                for o in state.last_24_hours
            ],
        )


class TaskRunRow(_Camel):
    """One task. Its ids, its owner's address, its timings, the *type* of an
    error and the reason a CV's HR was shown, nothing read out of a CV."""

    id: int
    task: str
    # The application or opening; null for the purge.
    subject_id: UUID | None
    hr_email: str | None
    state: TaskState
    attempt: int
    queued_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    error_type: str | None
    failure_reason: str | None
    # RUNNING for longer than the queue's reclaim window.
    stuck: bool

    @classmethod
    def of(cls, row: TaskRow) -> "TaskRunRow":
        run = row.run
        return cls(
            id=run.id,
            task=run.task_name,
            subject_id=run.subject_id,
            hr_email=row.hr_email,
            state=run.state,
            attempt=run.attempt,
            queued_at=run.queued_at,
            started_at=run.started_at,
            finished_at=run.finished_at,
            duration_ms=run.duration_ms,
            error_type=run.error_type,
            failure_reason=row.failure_reason,
            stuck=run.stuck,
        )


class TaskRunPage(_Camel):
    items: list[TaskRunRow]
    next_cursor: int | None
