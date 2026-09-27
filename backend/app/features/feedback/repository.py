"""Every query and write against `feedback`. The ORM does not leave this file."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.feedback.model import Feedback, FeedbackKind


async def insert(db: AsyncSession, feedback: Feedback) -> Feedback:
    db.add(feedback)
    await db.flush()
    return feedback


async def highest_milestone_rated(db: AsyncSession, hr_user_id: UUID) -> int:
    """The largest milestone this HR has answered, rated or dismissed; 0 for none."""
    highest = await db.scalar(
        select(func.max(Feedback.milestone)).where(
            Feedback.hr_user_id == hr_user_id, Feedback.kind == FeedbackKind.RATING
        )
    )
    return highest or 0
