"""The `/admin` HTTP contract. Counts only: no field here is read out of a CV."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.features.admin.service import HrRow, Overview
from app.features.cv_screenings.model import ScreeningDecision
from app.features.jobs.model import JobStatus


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


class AdminOverview(_Camel):
    """`GET /admin/overview`: the whole product in one response."""

    hr_users: HrUserCounts
    openings: OpeningCounts
    cvs: CvCounts
    # The latest screening of each CV, every decision, zero included.
    screenings: dict[ScreeningDecision, int]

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
        )


# The same page sizes every list in the product uses.
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


class HrUserRow(_Camel):
    """One HR in the owner's table. Their address and their counts — not their
    name, their company, or anything of their candidates'."""

    id: UUID
    email: str
    signed_up_at: datetime
    verified: bool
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
            openings=row.openings,
            cvs=row.cvs,
            last_active_at=row.last_active_at,
        )


class HrUserPage(_Camel):
    """One page of HRs, newest first. `nextCursor` is null on the last page."""

    items: list[HrUserRow]
    next_cursor: UUID | None
