"""Every query and write against `jobs`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a caller cannot ask for someone else's jobs or give a new one
away.
"""

from collections.abc import Collection, Sequence
from decimal import Decimal
from uuid import UUID

from sqlalchemy import ColumnExpressionArgument, Select, func, null, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.countries import RUPEE, currency_of
from app.core.ownership import Scope
from app.core.pay import SalaryPeriod, as_lpa
from app.features.jobs.model import DEFAULT_MIN_MATCH_PERCENT, Job, JobStatus, WorkMode

# The most openings one CV is matched against, the newest ones, if an HR ever
# has more open at once.
MAX_MATCHABLE = 200


async def get_by_id(scope: Scope, job_id: UUID) -> Job | None:
    """`None` for another HR's job, exactly as for one that was never created:
    a caller must not be able to tell those two apart by guessing an id."""
    return await scope.first(Job, Job.id == job_id)


async def by_ids(scope: Scope, job_ids: Collection[UUID]) -> Sequence[Job]:
    """These of the caller's jobs, archived or not. Another HR's id among them
    is simply not found."""
    if not job_ids:
        return []
    return await scope.all(Job, Job.id.in_(job_ids), limit=len(job_ids))


async def get_by_title(scope: Scope, title: str) -> Job | None:
    """A title is only unique within one HR's jobs, which is the whole reason
    this read is scoped, two HRs may both be hiring a Data Analyst."""
    return await scope.first(Job, Job.title == title)


async def list_page(
    scope: Scope,
    *,
    status: JobStatus | None,
    search: str | None,
    archived: bool,
    after: UUID | None,
    limit: int,
) -> Sequence[Job]:
    """One page of the caller's jobs, newest first.

    `archived` picks which of the two lists this is, the openings in play, or
    the ones put away. Never both: an archived job appearing among the live
    ones is the whole thing archiving was asked to stop.

    Keyset, not offset: `id` is a uuid7, so it already sorts by the moment the
    row was made, and paging on it means a job created while somebody is
    reading cannot shunt the next page and make them see a row twice, or miss
    one. `after` is the last id from the previous page.

    Returns up to `limit` rows; the caller asks for one more than it needs to
    find out whether another page exists.
    """
    criteria: list[ColumnExpressionArgument[bool]] = [
        Job.archived_at.is_not(None) if archived else Job.archived_at.is_(None)
    ]
    if status is not None:
        criteria.append(Job.status == status)
    if search:
        # `autoescape` so a title containing % or _ is searched for, not
        # treated as a pattern by whoever typed it.
        criteria.append(Job.title.icontains(search, autoescape=True))
    if after is not None:
        criteria.append(Job.id < after)

    return await scope.all(Job, *criteria, order_by=Job.id.desc(), limit=limit)


async def recruiting(scope: Scope) -> Sequence[Job]:
    """The caller's openings that are OPEN and not archived, newest first.

    Not paged: this is what a CV with no opening is matched against (T35.1),
    and every one of them is a candidate for it. An HR's live openings are
    tens; the ceiling is there so a runaway account cannot make one CV's
    matching read an unbounded list.
    """
    return await scope.all(
        Job,
        Job.status == JobStatus.OPEN,
        Job.archived_at.is_(None),
        order_by=Job.id.desc(),
        limit=MAX_MATCHABLE,
    )


async def insert(
    scope: Scope,
    *,
    title: str,
    description: str,
    status: JobStatus,
    department: str | None = None,
    location: str | None = None,
    work_mode: WorkMode | None = None,
    country: str | None = None,
    salary_min: int | None = None,
    salary_max: int | None = None,
    salary_period: SalaryPeriod | None = None,
    experience: str | None = None,
    notice_period: str | None = None,
    min_match_percent: int = DEFAULT_MIN_MATCH_PERCENT,
    max_hike_percent: int | None = None,
    ai_calls_enabled: bool = True,
    needs_work_rights: bool = False,
    sponsors_visa: bool = False,
    reviewed: bool = True,
) -> Job:
    """The detail fields default to `None` because the rows that existed before
    those columns did have none, and a caller that does not know them should
    say so rather than invent them. `reviewed=False` is a draft made from a JD
    alone, whose form the HR has not checked yet (`jobs.reviewed_at`)."""
    job = Job(
        title=title,
        description=description,
        status=status,
        department=department,
        location=location,
        work_mode=work_mode,
        country=country,
        salary_min=salary_min,
        salary_max=salary_max,
        salary_period=salary_period,
        experience=experience,
        notice_period=notice_period,
        min_match_percent=min_match_percent,
        max_hike_percent=max_hike_percent,
        ai_calls_enabled=ai_calls_enabled,
        needs_work_rights=needs_work_rights,
        sponsors_visa=sponsors_visa,
        # SQL NULL, not None: a None is left out of the INSERT on a
        # column with a server default, and the default would stamp it.
        **({} if reviewed else {"reviewed_at": null()}),
    )
    keep_pay_in_step(job)
    return await scope.insert(job)


def bars(scope: Scope) -> Select[tuple[UUID, int]]:
    """Each of the caller's openings and its strictness bar, as a subquery for
    the candidate lists to filter against (T39.2). Owner-filtered like every
    statement here: a bar is only ever compared with the caller's own CVs."""
    return select(Job.id, Job.min_match_percent).where(Job.hr_user_id == scope.hr_user_id)


def active(scope: Scope) -> Select[tuple[UUID]]:
    """The caller's openings still in use, open or on hold and not archived,
    as a subquery for the candidate lists. A closed or archived opening's
    candidates wait on nobody."""
    return select(Job.id).where(
        Job.hr_user_id == scope.hr_user_id,
        Job.status.in_([JobStatus.OPEN, JobStatus.HOLD]),
        Job.archived_at.is_(None),
    )


def every_bar() -> Select[tuple[UUID, int]]:
    """Every opening's bar, every HR's, **deliberately not scoped**, for the
    owner's counts (T41), which name nobody."""
    return select(Job.id, Job.min_match_percent)


async def status_counts(db: AsyncSession) -> list[tuple[str, int, int]]:
    """Each status, how many openings are in it, and how many of those are
    archived, every HR's, in one grouped query.

    **Deliberately not scoped**, for the owner dashboard (T41): numbers per
    status and no rows, so nothing here belongs to anybody. A status nobody's
    opening is in is simply absent; the caller fills it in.
    """
    rows = await db.execute(
        select(Job.status, func.count(), func.count(Job.archived_at)).group_by(Job.status)
    )
    return [(str(status), int(total), int(archived)) for status, total, archived in rows.all()]


async def unoffered_country_counts(db: AsyncSession) -> dict[str, int]:
    """How many openings' JDs named each country not offered (2026-10-11).
    **Not scoped**, for the owner dashboard: numbers per country, no rows."""
    rows = await db.execute(
        select(Job.unoffered_country, func.count())
        .where(Job.unoffered_country.is_not(None))
        .group_by(Job.unoffered_country)
    )
    return {str(country): int(count) for country, count in rows.all()}


async def counts_per_owner(db: AsyncSession, hr_user_ids: Collection[UUID]) -> dict[UUID, int]:
    """How many openings each of these HRs has, archived included, in one
    grouped query. **Not scoped**, for the owner's per-HR table (T41): it names
    the HRs it counts for, and returns a number for each. An HR with none is
    absent."""
    rows = await db.execute(
        select(Job.hr_user_id, func.count())
        .where(Job.hr_user_id.in_(hr_user_ids))
        .group_by(Job.hr_user_id)
    )
    return {hr_user_id: int(count) for hr_user_id, count in rows.all()}


async def own_counts(scope: Scope) -> dict[str, int]:
    """The caller's openings: every one, and the ones open and not archived."""
    return await scope.count_each(
        Job,
        {
            "total": [],
            "open": [Job.status == JobStatus.OPEN, Job.archived_at.is_(None)],
        },
    )


def keep_pay_in_step(job: Job) -> None:
    """Write what follows the country and the band: the currency, from the
    country (2026-10-07), and the legacy `salary_*_lpa` columns, from a band
    in rupees, so the previous release, if it is rolled back to, reads the
    band the HR set. A band in another currency has no lakhs."""
    job.currency = None if job.country is None else currency_of(job.country)
    rupees = currency_of(job.country) == RUPEE
    job.salary_min_lpa = _lpa(job.salary_min, job.salary_period) if rupees else None
    job.salary_max_lpa = _lpa(job.salary_max, job.salary_period) if rupees else None


def _lpa(rupees: int | None, period: str | None) -> Decimal | None:
    return None if rupees is None or period is None else as_lpa(rupees, period)
