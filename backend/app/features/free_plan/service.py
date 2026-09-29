"""What the free plan (D10) has left, for the pages to say so before a limit
refuses something rather than only after.

Read from the same counters the claims take from (`hr_users.claim`), so the
page and the refusal never disagree.
"""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.ownership import Scope
from app.features.hr_users import service as hr_users
from app.features.hr_users.service import Usage


@dataclass(frozen=True, slots=True)
class Allowance:
    """One of the free plan's limits: how much the HR has used, of how much."""

    used: int
    allowance: int


@dataclass(frozen=True, slots=True)
class FreePlan:
    cvs: Allowance
    jobs: Allowance
    ai_phone_screens: Allowance


async def of(db: AsyncSession, scope: Scope, settings: Settings) -> FreePlan:
    async def allowance(usage: Usage, allowed: int) -> Allowance:
        return Allowance(await hr_users.used(db, scope.hr_user_id, usage), allowed)

    return FreePlan(
        cvs=await allowance(Usage.CVS, settings.free_cv_allowance),
        jobs=await allowance(Usage.JOBS, settings.free_job_allowance),
        ai_phone_screens=await allowance(Usage.AI_CALLS, settings.free_interview_allowance),
    )
