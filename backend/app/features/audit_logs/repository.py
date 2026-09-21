"""Every write against `audit_logs`. The ORM does not leave this file.

Writes only. The table is append-only and nothing reads it yet — the HR-facing
trail is T20a — so there is no query here to keep scoped.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.audit_logs.model import AuditLog


async def insert(
    db: AsyncSession, *, action: str, hr_user_id: UUID | None, ip_address: str | None
) -> None:
    """One line in the trail.

    Nothing is returned: an audit row is written and never looked at again by
    the code that wrote it. `metadata` is left to its server default rather
    than passed as `{}`, so the column's own answer is the only answer.
    """
    db.add(AuditLog(action=action, hr_user_id=hr_user_id, ip_address=ip_address))
    await db.flush()
