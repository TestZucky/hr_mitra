"""The `/admin` endpoints. Wiring only, no rules live here.

**The first thing in the product that reads across HRs.** Every other query is
scoped by `hr_user_id` (T05); this router is the deliberate, named exception.
Everything on it sits behind `require_owner`, set on the router rather than per
endpoint so an endpoint added here cannot arrive without it, and the
cross-tenant sweep checks that it has not.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from app.core.config import Settings, app_settings
from app.core.db import db_session
from app.core.http import client_ip
from app.core.openapi import problems
from app.core.redis import redis_client
from app.features.admin import service
from app.features.admin.resource import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    AdminOverview,
    HrUserPage,
    HrUserRow,
    QueueNowResponse,
    QueueTask,
    TaskRunPage,
    TaskRunRow,
)
from app.features.task_runs.model import TaskState


async def require_owner(
    request: Request,
    db: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(app_settings)],
) -> None:
    """Let an owner through and record the read; **404 for everybody else**.

    Signed out, signed in as an HR, an account that has gone, or an owner's
    address on a session opened without the emailed code, all one 404,
    and **the framework's own**, so it is byte for byte what an unknown path
    gets. A 401, a 403 or even a 404 worded differently would tell whoever
    asked that `/admin` exists, and that is the owner's business alone.
    """
    hr_user_id: UUID | None = getattr(request.state, "hr_user_id", None)
    second_factor: bool = getattr(request.state, "second_factor", False)
    if hr_user_id is None or not await service.owner_viewed(
        db, settings, hr_user_id, client_ip(request), second_factor=second_factor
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


@router.get("/hr-users", responses=problems(404, 422))
async def hr_users(
    db: Annotated[AsyncSession, Depends(db_session)],
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> HrUserPage:
    """Every HR, newest first, with their openings, CVs and when they were last
    active (T41). `cursor` is the `nextCursor` of the page before.

    The one list in the product that is not one HR's own. Each HR's address is
    the only personal data on it, the thing that makes a row mean anything.
    """
    rows, next_cursor = await service.hr_users_page(db, after=cursor, limit=limit)
    return HrUserPage(items=[HrUserRow.of(row) for row in rows], next_cursor=next_cursor)


@router.get("/queue/now", responses=problems(404, 503))
async def queue_now(
    db: Annotated[AsyncSession, Depends(db_session)],
    redis: Annotated[Redis, Depends(redis_client)],
) -> QueueNowResponse:
    """What is on the queue this moment, from Redis, and how each task has
    done over the last 24 hours (T42). Read every few seconds by the Queue tab,
    so it is three Redis calls and one grouped query."""
    return QueueNowResponse.of(await service.queue_now(db, redis))


@router.get("/queue/tasks", responses=problems(404, 422))
async def queue_tasks(
    db: Annotated[AsyncSession, Depends(db_session)],
    task: QueueTask | None = None,
    state: TaskState | None = None,
    cursor: int | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> TaskRunPage:
    """Every task, newest first, narrowed by task and by state (T42). `cursor`
    is the `nextCursor` of the page before."""
    rows, next_cursor = await service.queue_tasks(
        db, task_name=task, state=state, after=cursor, limit=limit
    )
    return TaskRunPage(items=[TaskRunRow.of(row) for row in rows], next_cursor=next_cursor)
