"""Who the owner is, and the trail an owner's reads leave.

**The owner is an address on a list, not a kind of account** (D19). They sign
in as an ordinary HR; being on `OWNER_EMAILS` is what lets them read `/admin`
as well. D10 stands: no role column, and nothing an HR can do grants it.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.features.applications import service as applications
from app.features.audit_logs import service as audit
from app.features.cv_screenings import service as cv_screenings
from app.features.cv_screenings.model import ScreeningDecision
from app.features.hr_users import service as hr_users
from app.features.jobs import service as jobs

# How far back the CVs-per-day series goes.
SERIES_DAYS = 30

# Every read of `/admin`. The one place anybody sees across HRs, so the one
# read — with the file downloads — that is recorded as well as allowed.
ADMIN_VIEWED = "admin.viewed"


def is_owner(settings: Settings, email: str) -> bool:
    """Whether this address is on the list. Casefolded to match how the list
    was read: an HR's address is kept as they typed it."""
    return email.casefold() in settings.owner_emails


async def owner_viewed(
    db: AsyncSession, settings: Settings, hr_user_id: UUID, ip_address: str | None
) -> bool:
    """Record an owner's read and say `True`, or say `False` and record nothing.

    A refusal is not written down: it looks like any other unknown path, and a
    row per probe would be a trail somebody else can fill. The read goes in the
    request's own transaction, so a request that fails shows nothing and leaves
    nothing.
    """
    profile = await hr_users.profile_for(db, hr_user_id)
    if profile is None or not is_owner(settings, profile.email):
        return False
    await audit.record(db, action=ADMIN_VIEWED, hr_user_id=hr_user_id, ip_address=ip_address)
    return True


@dataclass(frozen=True, slots=True)
class Overview:
    """The whole product in numbers: counts, never contents (T41)."""

    signups: hr_users.Signups
    openings: jobs.Openings
    uploads: applications.Uploads
    decisions: dict[ScreeningDecision, int]


async def overview(db: AsyncSession) -> Overview:
    """Each figure is one aggregate over its whole table, asked of the feature
    that owns it — never a query per HR. **No cache**: the tables are small,
    and a stale count is a wrong one."""
    return Overview(
        signups=await hr_users.signups(db),
        openings=await jobs.openings(db),
        uploads=await applications.uploads(db, SERIES_DAYS),
        decisions=await cv_screenings.standing_decisions(db),
    )
