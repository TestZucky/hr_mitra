"""Every query and write against `jobs`. The ORM does not leave this file."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.jobs.model import Job, JobStatus


async def get_by_title(session: AsyncSession, hr_user_id: UUID, title: str) -> Job | None:
    """Scoped to the owner, like every read here (D10): a title is only unique
    within one HR's jobs, and one HR must never see another's row."""
    rows = await session.scalars(
        select(Job).where(Job.hr_user_id == hr_user_id, Job.title == title)
    )
    return rows.first()


async def insert(
    session: AsyncSession,
    *,
    hr_user_id: UUID,
    title: str,
    description: str,
    status: JobStatus,
) -> Job:
    job = Job(hr_user_id=hr_user_id, title=title, description=description, status=status)
    session.add(job)
    await session.flush()
    return job
