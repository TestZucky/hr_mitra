"""The `/jobs` endpoints. Wiring only — no rules live here."""

from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import db_session
from app.core.http import client_ip
from app.core.openapi import problems
from app.core.ownership import CallerScope
from app.core.queue import TaskQueue
from app.core.storage import ObjectStore
from app.features.jobs import service
from app.features.jobs.model import JobStatus
from app.features.jobs.resource import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    MAX_SEARCH_LENGTH,
    JdDownload,
    JobChanges,
    JobPage,
    JobResponse,
    NewJob,
    RequirementsCorrection,
    RequirementsResponse,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])

Session = Annotated[AsyncSession, Depends(db_session)]


async def store_of(request: Request) -> ObjectStore:
    """The instance's object store, chosen at startup.

    Here rather than in `app/core/storage.py` for the same reason `mailer_of`
    lives in `auth`: the accessor belongs to the feature that needs one. It moves
    down when T14 needs it too.
    """
    store: ObjectStore = request.app.state.object_store
    return store


Store = Annotated[ObjectStore, Depends(store_of)]


async def queue_of(request: Request, background: BackgroundTasks) -> TaskQueue:
    """This request's way of putting work on the queue.

    Built per request rather than at startup, because it publishes through the
    response's background tasks — which is what puts the send after the
    session commits. Here for the same reason `store_of` is: the accessor
    belongs to the feature that needs one, and it moves down when T14 does.
    """
    return TaskQueue(request.app.state.broker, background)


Queue = Annotated[TaskQueue, Depends(queue_of)]


@router.post("", status_code=status.HTTP_201_CREATED, responses=problems(401, 403, 422))
async def create_job(
    db: Session,
    scope: CallerScope,
    queue: Queue,
    request: Request,
    response: Response,
    body: NewJob,
) -> JobResponse:
    """Open a job, as a draft.

    `scope` rather than a session alone: it carries the caller, and it is what
    stamps the new row with an owner — the request body has no say in whose
    job this is.
    """
    job = await service.create(
        db,
        scope,
        queue,
        client_ip(request),
        title=body.title,
        description=body.description,
        department=body.department,
        location=body.location,
        salary_min_lpa=body.salary_min_lpa,
        salary_max_lpa=body.salary_max_lpa,
        experience=body.experience,
        notice_period=body.notice_period,
    )
    # The canonical URL of what was just made. `GET` on it arrives with
    # T08.2; the address is the resource's either way.
    response.headers["Location"] = f"{router.prefix}/{job.id}"
    return JobResponse.of(job)


@router.get("", responses=problems(401, 422))
async def list_jobs(
    scope: CallerScope,
    status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=MAX_SEARCH_LENGTH)] = None,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> JobPage:
    """The caller's jobs, newest first.

    `status` and `search` narrow it; `cursor` is the `nextCursor` of the page
    before. Paginated from the first day it exists, because a list endpoint
    that is not is one that works until a customer is successful.
    """
    page, next_cursor = await service.list_page(
        scope, status=status_filter, search=search, after=cursor, limit=limit
    )
    return JobPage(items=[JobResponse.of(job) for job in page], next_cursor=next_cursor)


@router.get("/{job_id}", responses=problems(401, 404, 422))
async def read_job(scope: CallerScope, job_id: UUID) -> JobResponse:
    """One job of the caller's. 404 for anybody else's, and for one that was
    never created — the two are deliberately the same answer."""
    return JobResponse.of(await service.get(scope, job_id))


@router.put("/{job_id}/jd", responses=problems(401, 403, 404, 409, 413, 422))
async def upload_jd(
    db: Session,
    scope: CallerScope,
    store: Store,
    request: Request,
    job_id: UUID,
    file: Annotated[UploadFile, File(description="The job description, PDF or .docx")],
) -> JobResponse:
    """Attach the job description document to an opening.

    `PUT`, because a job has at most one of these and sending another replaces
    it — the same request twice leaves the same job, which is what `POST` here
    would not promise.

    The type is decided by reading the file, not by what the client called it.
    413 is listed because a body over the limit is refused before this function
    exists (`app/core/request_limits.py`), and a client should find that in the
    schema rather than in production.
    """
    job = await service.attach_jd(
        db,
        scope,
        store,
        client_ip(request),
        job_id,
        file_name=file.filename,
        # Bounded by the request limit, which has already turned away anything
        # too big to hold — so this reads a file that is known to fit.
        data=await file.read(),
    )
    return JobResponse.of(job)


@router.get("/{job_id}/jd", responses=problems(401, 404, 422))
async def download_jd(
    db: Session, scope: CallerScope, store: Store, request: Request, job_id: UUID
) -> JdDownload:
    """A short-lived link to this job's description document.

    404 both for a job that is not the caller's and for one of theirs with no
    file attached; the `code` tells them apart. The link expires, so it is
    fetched when the download is wanted rather than kept.
    """
    url, file_name = await service.jd_download_url(db, scope, store, client_ip(request), job_id)
    return JdDownload(url=url, file_name=file_name)


@router.get("/{job_id}/requirements", responses=problems(401, 404, 422))
async def read_requirements(scope: CallerScope, job_id: UUID) -> RequirementsResponse:
    """What this opening asks of a candidate, and whether it has been read yet.

    Its own endpoint rather than a field on the job: the list is long enough to
    weigh down `GET /jobs`, which returns twenty of them, and the screen that
    edits it (T13.3) is not the screen that lists openings.

    Not recorded in the audit trail — this is the HR looking at their own
    dashboard. The correction below is what changes something, and that is
    recorded.
    """
    return RequirementsResponse.of(await service.get(scope, job_id))


@router.put("/{job_id}/requirements", responses=problems(401, 404, 409, 422))
async def replace_requirements(
    db: Session, scope: CallerScope, request: Request, job_id: UUID, body: RequirementsCorrection
) -> RequirementsResponse:
    """Replace what this opening asks for with the HR's own list.

    `PUT`, because the body is the whole list: sending it twice leaves the same
    job, which is what a screen with a save button needs and what `PATCH` here
    would not promise. An empty list is a valid answer and is not the same as
    never having looked — the status says which.

    409 for a closed job, the same as editing one.
    """
    job = await service.correct_requirements(
        db, scope, client_ip(request), job_id, body.extracted()
    )
    return RequirementsResponse.of(job)


@router.patch("/{job_id}", responses=problems(401, 404, 409, 422))
async def update_job(
    db: Session,
    scope: CallerScope,
    queue: Queue,
    request: Request,
    job_id: UUID,
    body: JobChanges,
) -> JobResponse:
    """Edit an opening, and move it through its life.

    Fields left out are unchanged; an explicit `null` clears an optional one.
    `status` moves the job — forwards only, and 409 when it cannot go where it
    was asked to.
    """
    job = await service.update(db, scope, queue, client_ip(request), job_id, body.changes())
    return JobResponse.of(job)
