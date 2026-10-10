"""Who the owner is, and the trail an owner's reads leave.

**The owner is an address on a list, not a kind of account** (D19). They sign
in as an ordinary HR; being on `OWNER_EMAILS` is what lets them read `/admin`
as well. D10 stands: no role column, and nothing an HR can do grants it.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import queue
from app.core.config import Settings
from app.core.countries import COUNTRIES
from app.features.applications import service as applications
from app.features.audit_logs import service as audit
from app.features.cv_screenings import service as cv_screenings
from app.features.cv_screenings.model import ScreeningDecision
from app.features.hr_users import service as hr_users
from app.features.jobs import service as jobs
from app.features.task_runs import service as task_runs
from app.features.task_runs.model import TaskState

# How far back the CVs-per-day series goes.
SERIES_DAYS = 30

# Every read of `/admin`. The one place anybody sees across HRs, so the one
# read, with the file downloads, that is recorded as well as allowed.
ADMIN_VIEWED = "admin.viewed"


def is_owner(settings: Settings, email: str) -> bool:
    """Whether this address is on the list. Lowercased to match how the list
    was read: an HR's address is kept as they typed it. `lower()` rather than
    `casefold()`, because it is what `citext` compares by, so an address is an
    owner's exactly when the database would call it the same address; casefold
    would also match, say, `ss` to `ß`, which are two accounts here."""
    return email.lower() in settings.owner_emails


async def owner_viewed(
    db: AsyncSession,
    settings: Settings,
    hr_user_id: UUID,
    ip_address: str | None,
    *,
    second_factor: bool,
) -> bool:
    """Record an owner's read and say `True`, or say `False` and record nothing.

    **An owner's address is not enough on its own**: the session must have been
    opened through the emailed code too (`second_factor`, D22), so a password
    alone never reads across HRs, whichever way the session came about.

    A refusal is not written down: it looks like any other unknown path, and a
    row per probe would be a trail somebody else can fill. The read goes in the
    request's own transaction, so a request that fails shows nothing and leaves
    nothing.
    """
    if not second_factor:
        return False
    profile = await hr_users.profile_for(db, hr_user_id)
    if profile is None or not is_owner(settings, profile.email):
        return False
    await audit.record(db, action=ADMIN_VIEWED, hr_user_id=hr_user_id, ip_address=ip_address)
    return True


@dataclass(frozen=True, slots=True)
class WaitingCountry:
    """A country no opening can be in yet, and the interest in it (2026-10-11):
    HRs who signed up from it, and JDs that named it."""

    code: str
    hr_users: int
    jds: int


@dataclass(frozen=True, slots=True)
class Overview:
    """The whole product in numbers: counts, never contents (T41)."""

    signups: hr_users.Signups
    openings: jobs.Openings
    uploads: applications.Uploads
    decisions: dict[ScreeningDecision, int]
    waiting: list[WaitingCountry]


async def _waiting_countries(db: AsyncSession) -> list[WaitingCountry]:
    """Every country not offered that anybody signed up from or a JD named,
    the most asked for first."""
    signups = await hr_users.signups_per_country(db)
    jds = await jobs.jds_per_unoffered_country(db)
    waiting = [
        WaitingCountry(code, signups.get(code, 0), jds.get(code, 0))
        for code in (signups.keys() | jds.keys()) - COUNTRIES.keys()
    ]
    return sorted(waiting, key=lambda country: (-(country.hr_users + country.jds), country.code))


async def overview(db: AsyncSession) -> Overview:
    """Each figure is one aggregate over its whole table, asked of the feature
    that owns it, never a query per HR. **No cache**: the tables are small,
    and a stale count is a wrong one."""
    return Overview(
        signups=await hr_users.signups(db),
        openings=await jobs.openings(db),
        uploads=await applications.uploads(db, SERIES_DAYS),
        decisions=await cv_screenings.standing_decisions(
            db, applications.bar_of_every_application()
        ),
        waiting=await _waiting_countries(db),
    )


@dataclass(frozen=True, slots=True)
class HrRow:
    """One line of the owner's per-HR table: the account and its counts."""

    account: hr_users.Account
    openings: int
    cvs: int
    # When they last did anything the audit trail records; `None` if nothing.
    last_active_at: datetime | None


async def hr_users_page(
    db: AsyncSession, *, after: UUID | None, limit: int
) -> tuple[list[HrRow], UUID | None]:
    """A page of every HR, newest first, each with their counts.

    **Four queries per page, however long it is**: the page, then each count
    grouped over the page's ids, never a query per row.
    """
    accounts, next_cursor = await hr_users.accounts_page(db, after=after, limit=limit)
    ids = [account.hr_user_id for account in accounts]
    if not ids:
        return [], None
    openings = await jobs.openings_per_hr(db, ids)
    cvs = await applications.cvs_per_hr(db, ids)
    seen = await audit.last_active(db, ids)
    rows = [
        HrRow(
            account=account,
            openings=openings[account.hr_user_id],
            cvs=cvs[account.hr_user_id],
            last_active_at=seen.get(account.hr_user_id),
        )
        for account in accounts
    ]
    return rows, next_cursor


@dataclass(frozen=True, slots=True)
class QueueNow:
    """The queue this moment (from Redis) and its last day (from `task_runs`)."""

    depth: queue.QueueDepth
    last_24_hours: list[task_runs.Outcomes]


async def queue_now(db: AsyncSession, redis: Redis) -> QueueNow:
    return QueueNow(
        depth=await queue.depth(redis), last_24_hours=await task_runs.recent_outcomes(db)
    )


@dataclass(frozen=True, slots=True)
class TaskRow:
    """One task, with the owner's address and, for a CV that failed, the
    reason the HR was shown."""

    run: task_runs.Run
    hr_email: str | None
    failure_reason: str | None


async def queue_tasks(
    db: AsyncSession,
    *,
    task_name: str | None,
    state: TaskState | None,
    after: int | None,
    limit: int,
) -> tuple[list[TaskRow], int | None]:
    """A page of tasks, newest first. Three queries a page: the tasks, then
    the addresses and the reasons for all of them at once."""
    runs, next_cursor = await task_runs.runs_page(
        db, task_name=task_name, state=state, after=after, limit=limit
    )
    emails = await hr_users.emails_of(db, {run.hr_user_id for run in runs if run.hr_user_id})
    # Only a CV's reason is written for the HR to read; an opening whose
    # requirements could not be read has none.
    reasons = await applications.failure_reasons(
        db, {run.subject_id for run in runs if run.subject_id and run.state == TaskState.FAILED}
    )
    rows = [
        TaskRow(
            run=run,
            hr_email=emails.get(run.hr_user_id) if run.hr_user_id else None,
            failure_reason=reasons.get(run.subject_id) if run.subject_id else None,
        )
        for run in runs
    ]
    return rows, next_cursor
