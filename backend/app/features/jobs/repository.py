"""Every query and write against `jobs`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a caller cannot ask for someone else's jobs or give a new one
away.
"""

from collections.abc import Sequence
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


async def insert(scope: Scope, *, title: str, description: str, status: JobStatus) -> Job:
    return await scope.insert(Job(title=title, description=description, status=status))
