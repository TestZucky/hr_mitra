"""The rules about job openings, with no idea that HTTP exists."""

import logging
from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, NotFoundError
from app.core.ownership import Scope
from app.features.audit_logs import service as audit_logs
from app.features.hr_users import service as hr_users
from app.features.jobs import repository
from app.features.jobs.model import Job, JobStatus

logger = logging.getLogger(__name__)

# What this event is called in `audit_logs`. Never reword one in use: the trail
# is read by matching on it.
JOB_CREATED = "job.created"

ENTITY = "job"

_UNVERIFIED = "Confirm your email address before creating a job."


async def create(
    db: AsyncSession,
    scope: Scope,
    ip: str,
    *,
    title: str,
    description: str,
    department: str,
    location: str,
    salary_min_lpa: Decimal,
    salary_max_lpa: Decimal,
    experience: str | None,
    notice_period: str | None,
) -> Job:
    """Open a job, as a draft.

    **Refused until the address is confirmed** (D4). Signup is open, so an
    unverified account is somebody who typed an address, not somebody who has
    one — and everything a job leads to costs money or reaches a candidate.
    403 rather than 404: the caller is who they say they are, they simply may
    not do this yet, and hiding that would leave them with nothing to fix.
    """
    if not await hr_users.has_verified_email(db, scope.hr_user_id):
        raise ForbiddenError(_UNVERIFIED, code="EMAIL_NOT_VERIFIED")

    job = await repository.insert(
        scope,
        title=title,
        description=description,
        # A new opening is always a draft — the only button on the form says
        # so. Publishing one is a change to a job that already exists.
        status=JobStatus.DRAFT,
        department=department,
        location=location,
        salary_min_lpa=salary_min_lpa,
        salary_max_lpa=salary_max_lpa,
        experience=experience,
        notice_period=notice_period,
    )

    # The caller's transaction: the row and the record of it being written
    # commit together, or neither does.
    await audit_logs.record(
        db,
        action=JOB_CREATED,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=job.id,
    )
    # Ids, never the title: a job title names the role a real company is
    # hiring for, and logs are not the place for a customer's business.
    logger.info(
        "job created",
        extra={"event": JOB_CREATED, "hrUserId": str(scope.hr_user_id), "jobId": str(job.id)},
    )
    return job


async def get(scope: Scope, job_id: UUID) -> Job:
    """One of the caller's jobs.

    **404 for another HR's, exactly as for one that never existed.** The scope
    returns nothing either way, and a 403 here would confirm the id is real —
    turning the detail endpoint into a way to ask which ids exist.
    """
    job = await repository.get_by_id(scope, job_id)
    if job is None:
        raise NotFoundError("No such job.")
    return job


async def list_page(
    scope: Scope,
    *,
    status: JobStatus | None,
    search: str | None,
    after: UUID | None,
    limit: int,
) -> tuple[Sequence[Job], UUID | None]:
    """A page of the caller's jobs, and the cursor for the next one.

    Asks for one more row than the page holds. That extra row is never
    returned — it is only how the answer to "is there more?" is obtained
    without counting the whole table to find out.
    """
    found = await repository.list_page(
        scope, status=status, search=search, after=after, limit=limit + 1
    )
    page = found[:limit]
    next_cursor = page[-1].id if len(found) > limit else None
    return page, next_cursor
