"""Every query and write against `jobs`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a caller cannot ask for someone else's jobs or give a new one
away.
"""

from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from app.core.ownership import Scope
from app.features.jobs.model import Job, JobStatus


async def get_by_id(scope: Scope, job_id: UUID) -> Job | None:
    """`None` for another HR's job, exactly as for one that was never created:
    a caller must not be able to tell those two apart by guessing an id."""
    return await scope.first(Job, Job.id == job_id)


async def get_by_title(scope: Scope, title: str) -> Job | None:
    """A title is only unique within one HR's jobs, which is the whole reason
    this read is scoped — two HRs may both be hiring a Data Analyst."""
    return await scope.first(Job, Job.title == title)


async def list_all(scope: Scope) -> Sequence[Job]:
    """Every job the caller owns, and no one else's."""
    return await scope.all(Job)


async def insert(
    scope: Scope,
    *,
    title: str,
    description: str,
    status: JobStatus,
    department: str | None = None,
    location: str | None = None,
    salary_min_lpa: Decimal | None = None,
    salary_max_lpa: Decimal | None = None,
    experience: str | None = None,
    notice_period: str | None = None,
) -> Job:
    """The detail fields default to `None` because the rows that existed before
    those columns did have none, and a caller that does not know them should
    say so rather than invent them."""
    return await scope.insert(
        Job(
            title=title,
            description=description,
            status=status,
            department=department,
            location=location,
            salary_min_lpa=salary_min_lpa,
            salary_max_lpa=salary_max_lpa,
            experience=experience,
            notice_period=notice_period,
        )
    )
