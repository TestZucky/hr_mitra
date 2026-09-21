"""Every query and write against `jobs`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a caller cannot ask for someone else's jobs or give a new one
away.
"""

from app.core.ownership import Scope
from app.features.jobs.model import Job, JobStatus


async def get_by_title(scope: Scope, title: str) -> Job | None:
    """A title is only unique within one HR's jobs, which is the whole reason
    this read is scoped — two HRs may both be hiring a Data Analyst."""
    return await scope.first(Job, Job.title == title)


async def insert(scope: Scope, *, title: str, description: str, status: JobStatus) -> Job:
    return await scope.insert(Job(title=title, description=description, status=status))
