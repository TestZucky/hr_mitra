"""The `/jobs/{job_id}/applications` endpoints. Wiring only — no rules live here."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, app_settings
from app.core.db import db_session
from app.core.http import client_ip
from app.core.openapi import problems
from app.core.ownership import CallerScope
from app.core.queue import Queue
from app.core.storage import Store
from app.features.applications import service
from app.features.applications.resource import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    ApplicationPage,
    ApplicationSummary,
    UploadResult,
)

# A sub-resource of the opening, which is what the repo's convention for a file
# is (T09.2) and what `docs/database-schema.md` describes. Its own router rather
# than a handful of paths on the jobs one, because the feature owns its own
# folder — `main.py` is where the two are mounted side by side.
router = APIRouter(prefix="/jobs/{job_id}/applications", tags=["applications"])

Session = Annotated[AsyncSession, Depends(db_session)]
AppSettings = Annotated[Settings, Depends(app_settings)]


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    responses=problems(401, 403, 404, 409, 413, 422),
)
async def upload_cvs(
    db: Session,
    scope: CallerScope,
    store: Store,
    queue: Queue,
    settings: AppSettings,
    request: Request,
    job_id: UUID,
    files: Annotated[list[UploadFile], File(description="The CVs, PDF or .docx")],
) -> UploadResult:
    """Send a batch of CVs to an opening.

    **202, not 201.** The request stores the files and writes a row for each,
    then answers — the screening they are for happens on the worker afterwards,
    and the rows move on their own. A client watches them through
    `GET /jobs/{job_id}/applications` (T14.2) rather than by holding this
    request open.

    One status whatever the mix: what happened to each file is in the body, and
    a batch of a hundred CVs with one PNG in it is not a failed request. The
    refusals that *are* the request's — no files, too many, an opening that is
    not the caller's or is closed, an exhausted free allowance — come back as
    problem documents.

    413 is listed because a body over the limit is refused before this function
    exists (`app/core/request_limits.py`), and a client should find that in the
    schema rather than in production.
    """
    accepted, rejected = await service.upload_cvs(
        db,
        scope,
        store,
        queue,
        client_ip(request),
        job_id,
        # `UploadFile` satisfies `IncomingFile`, which is all the service knows
        # about a file: the bytes are read from each one in turn rather than
        # handed over in a list, so a fifty-megabyte batch is never in memory
        # at once.
        files=list(files),
        free_cv_allowance=settings.free_cv_allowance,
    )
    return UploadResult.of(accepted, rejected)


@router.get("", responses=problems(401, 404, 422))
async def list_applications(
    scope: CallerScope,
    job_id: UUID,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> ApplicationPage:
    """The CVs sent to one of the caller's openings, newest first.

    `cursor` is the `nextCursor` of the page before. Paginated from the first
    day it exists, because one upload is a hundred rows.

    **This is what a screen polls** while a batch is being screened (T14.4), so
    it is deliberately cheap: three queries whatever the page size — the
    opening, the page, its decisions — and none of the CV text or parsed data,
    which are the detail page's (T19).

    Not recorded in the audit trail: this is the HR looking at their own
    dashboard, the same as listing jobs. Opening a *file* is the action worth
    accounting for, and that is a different endpoint.
    """
    page, decisions, next_cursor = await service.list_page(scope, job_id, after=cursor, limit=limit)
    return ApplicationPage(
        items=[
            ApplicationSummary.of(application, decisions.get(application.id))
            for application in page
        ],
        next_cursor=next_cursor,
    )
