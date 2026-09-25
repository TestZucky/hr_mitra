"""Every query and write against `audit_logs`. The ORM does not leave this file.

**This is the one owned read in the product that `Scope` does not build.**
`audit_logs` is deliberately not an `Owned` table: its `hr_user_id` is nullable,
because a sign-in attempt against an address nobody has belongs to nobody, and
it survives the account rather than cascading with it (T30). `Scope` filters
`Owned` models and nothing else, so the owner filter below is applied by hand —
which makes it the one place in the product where forgetting it would leak one
HR's trail to another, and why it is written once, here, with a test that says
so rather than a comment that hopes so.
"""

from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnExpressionArgument, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.audit_logs.model import AuditLog


async def insert(
    db: AsyncSession,
    *,
    action: str,
    hr_user_id: UUID | None,
    ip_address: str | None,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
) -> None:
    """One line in the trail.

    Nothing is returned: an audit row is written and never looked at again by
    the code that wrote it. `metadata` is left to its server default rather
    than passed as `{}`, so the column's own answer is the only answer.

    `entity_type` and `entity_id` name what the action was done to, for the
    actions that were done to something — a sign-in is not, creating a job is.
    """
    db.add(
        AuditLog(
            action=action,
            hr_user_id=hr_user_id,
            ip_address=ip_address,
            entity_type=entity_type,
            entity_id=entity_id,
        )
    )
    await db.flush()


async def page_for(
    db: AsyncSession,
    hr_user_id: UUID,
    *,
    action: str | None = None,
    category: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    after: int | None = None,
    limit: int,
) -> list[AuditLog]:
    """One page of this HR's own entries, newest first (T20a.2).

    **`hr_user_id` is compared, never defaulted.** An equality test also
    excludes the rows whose owner is null — the failed sign-ins against
    addresses nobody has — which is right: they name nobody, so they are
    nobody's to read.

    Keyset on `id`, which is a `bigint identity` and therefore already in
    written order. Offset paging would let a row written while somebody reads
    shunt the page along; on a table this one appends to on every request, that
    is not a theoretical problem.

    `since` is inclusive and `until` exclusive, so a day is `[00:00, 00:00)` and
    two adjacent days cannot both claim the same entry.
    """
    criteria: list[ColumnExpressionArgument[bool]] = [AuditLog.hr_user_id == hr_user_id]
    if action is not None:
        criteria.append(AuditLog.action == action)
    if category is not None:
        # The actions are named `feature.what_happened`, so the prefix is the
        # feature — which is the grouping a person actually reads by: "anything
        # about candidates", not `application.cv_downloaded`.
        criteria.append(AuditLog.action.startswith(f"{category}."))
    if since is not None:
        criteria.append(AuditLog.created_at >= since)
    if until is not None:
        criteria.append(AuditLog.created_at < until)
    if after is not None:
        criteria.append(AuditLog.id < after)

    rows = await db.scalars(
        select(AuditLog).where(*criteria).order_by(AuditLog.id.desc()).limit(limit)
    )
    return list(rows.all())


async def latest_per_hr(db: AsyncSession, hr_user_ids: Collection[UUID]) -> dict[UUID, datetime]:
    """When each of these HRs last did something the trail records, in one
    grouped query over the `(hr_user_id, created_at)` index. For the owner's
    per-HR table (T41); an HR with no entries is absent."""
    rows = await db.execute(
        select(AuditLog.hr_user_id, func.max(AuditLog.created_at))
        .where(AuditLog.hr_user_id.in_(hr_user_ids))
        .group_by(AuditLog.hr_user_id)
    )
    return {hr_user_id: last for hr_user_id, last in rows.all() if hr_user_id is not None}
