"""The `/audit-logs` endpoint. Wiring only — no rules live here."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import db_session
from app.core.openapi import problems
from app.core.ownership import CallerId
from app.features.audit_logs import service
from app.features.audit_logs.resource import (
    DEFAULT_PAGE_SIZE,
    MAX_ACTION_LENGTH,
    MAX_PAGE_SIZE,
    AuditPage,
)
from app.features.audit_logs.service import Category

router = APIRouter(prefix="/audit-logs", tags=["audit"])

# Spelled here as the other feature routers spell it: a route asks for a
# session, not for the factory that makes one.
Session = Annotated[AsyncSession, Depends(db_session)]


@router.get("", responses=problems(401, 422))
async def list_audit_entries(
    db: Session,
    hr_user_id: CallerId,
    cursor: int | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    action: Annotated[str | None, Query(max_length=MAX_ACTION_LENGTH)] = None,
    category: Category | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> AuditPage:
    """What this account has done, newest first.

    Under D10 there are no administrators, so this is **not** an oversight
    console: it is the HR's own record, and the question it answers is "did I
    do that, or did somebody with my password?".

    `action` is an exact match on the API's own vocabulary
    (`application.cv_downloaded`); `category` is the feature it belongs to, for
    a person who wants everything about candidates rather than one kind of
    event. `since` is inclusive and `until` exclusive, so two adjacent days
    cannot both claim the same entry.

    **Only the caller's own entries, ever.** There is no parameter that could
    ask for anybody else's, and the rows whose owner is null — a sign-in tried
    against an address nobody has — belong to nobody and appear in no trail.

    Not itself audited: reading your own history is not an action a history is
    kept of, and a record that grew every time it was read would drown the
    events worth finding.
    """
    return AuditPage.of(
        await service.trail_for(
            db,
            hr_user_id,
            action=action,
            category=category,
            since=since,
            until=until,
            after=cursor,
            limit=limit,
        )
    )
