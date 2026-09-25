"""The `/admin` endpoints. Wiring only — no rules live here.

**The first thing in the product that reads across HRs.** Every other query is
scoped by `hr_user_id` (T05); this router is the deliberate, named exception.
Everything on it sits behind `require_owner`, set on the router rather than per
endpoint so an endpoint added here cannot arrive without it — and the
cross-tenant sweep checks that it has not.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from app.core.config import Settings, app_settings
from app.core.db import db_session
from app.core.http import client_ip
from app.core.openapi import problems
from app.features.admin import service
from app.features.admin.resource import AdminOverview


async def require_owner(
    request: Request,
    db: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(app_settings)],
) -> None:
    """Let an owner through and record the read; **404 for everybody else**.

    Signed out, signed in as an HR, or an account that has gone — all one 404,
    and **the framework's own**, so it is byte for byte what an unknown path
    gets. A 401, a 403 or even a 404 worded differently would tell whoever
    asked that `/admin` exists, and that is the owner's business alone.
    """
    hr_user_id: UUID | None = getattr(request.state, "hr_user_id", None)
    if hr_user_id is None or not await service.owner_viewed(
        db, settings, hr_user_id, client_ip(request)
    ):
        raise HTTPException(status_code=404)


router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_owner)])


@router.get("/overview", responses=problems(404))
async def overview(db: Annotated[AsyncSession, Depends(db_session)]) -> AdminOverview:
    """HRs, openings, CVs and screenings, counted across the whole product (T41).

    Counts, never contents: nothing here names a candidate or quotes a CV. The
    read is in the audit log, like every read of `/admin`.
    """
    return AdminOverview.of(await service.overview(db))
