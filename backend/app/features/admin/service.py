"""Who the owner is, and the trail an owner's reads leave.

**The owner is an address on a list, not a kind of account** (D19). They sign
in as an ordinary HR; being on `OWNER_EMAILS` is what lets them read `/admin`
as well. D10 stands: no role column, and nothing an HR can do grants it.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.features.audit_logs import service as audit
from app.features.hr_users import service as hr_users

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
