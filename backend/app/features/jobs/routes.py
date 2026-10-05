"""The `/jobs` endpoints. Wiring only, no rules live here."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, app_settings
from app.core.db import db_session
from app.core.http import client_ip
from app.core.openapi import problems
from app.core.ownership import CallerScope, Scope
from app.core.queue import Queue, TaskQueue
from app.core.redis import redis_client
from app.core.storage import Store
from app.features.applications import service as applications
from app.features.interviews import service as interviews
from app.features.interviews.names import queue_interview_invite
from app.features.jobs import service
from app.features.jobs.model import Job, JobStatus
from app.features.jobs.resource import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    MAX_SEARCH_LENGTH,
    JdDownload,
    JobChanges,
    JobForm,
    JobPage,
    JobResponse,
    NewJob,
    RequirementsCorrection,
    RequirementsResponse,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])

Session = Annotated[AsyncSession, Depends(db_session)]
RedisClient = Annotated[Redis, Depends(redis_client)]
AppSettings = Annotated[Settings, Depends(app_settings)]


@router.post("", status_code=status.HTTP_201_CREATED, responses=problems(401, 403, 422))
async def create_job(
    db: Session,
    scope: CallerScope,
    queue: Queue,
    settings: AppSettings,
    request: Request,
    response: Response,
    body: NewJob,
) -> JobResponse:
    """Open a job, as a draft.

    `scope` rather than a session alone: it carries the caller, and it is what
    stamps the new row with an owner, the request body has no say in whose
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
        work_mode=body.work_mode,
        salary_min=body.salary_min,
        salary_max=body.salary_max,
        salary_period=body.salary_period,
        experience=body.experience,
        notice_period=body.notice_period,
        min_match_percent=body.min_match_percent,
        max_hike_percent=body.max_hike_percent,
        ai_calls_enabled=body.ai_calls_enabled,
        ai_call_limit=body.ai_call_limit,
        free_job_allowance=settings.free_job_allowance,
    )
    # The canonical URL of what was just made. `GET` on it arrives with
    # T08.2; the address is the resource's either way.
    response.headers["Location"] = f"{router.prefix}/{job.id}"
    return JobResponse.of(job)


@router.post(
    "/drafts", status_code=status.HTTP_201_CREATED, responses=problems(401, 403, 413, 422, 429)
)
async def create_draft(
    db: Session,
    scope: CallerScope,
    client: RedisClient,
    queue: Queue,
    store: Store,
    request: Request,
    response: Response,
    file: Annotated[
        UploadFile | None, File(description="The job description, PDF or .docx")
    ] = None,
    description: Annotated[str, Form(description="Or a few lines about the role")] = "",
) -> JobResponse:
    """Open a draft from a job description alone (JD-first, 2026-10-05).

    The JD as a file or as typed text, one of the two. It is read once, and
    that read fills in the form too; `reviewedAt` stays null until the HR
    checks the form with `POST /jobs/{id}/review`, and only then does the
    opening count against the free plan. 429 on the JD meter.
    """
    job = await service.create_draft(
        db,
        scope,
        client,
        queue,
        store,
        client_ip(request),
        description=description,
        file_name=file.filename if file else None,
        # One byte past the cap, never the whole file (see `upload_jd`).
        data=await file.read(service.MAX_JD_BYTES + 1) if file else None,
    )
    response.headers["Location"] = f"{router.prefix}/{job.id}"
    return JobResponse.of(job)


@router.post("/{job_id}/review", responses=problems(401, 403, 404, 409, 422))
async def review_job(
    db: Session,
    scope: CallerScope,
    settings: AppSettings,
    request: Request,
    job_id: UUID,
    body: JobForm,
) -> JobResponse:
    """Save the checked form of a draft made from a JD alone. From here it
    counts against the free plan (403 past it) and can be published; 409 for
    one already reviewed, which is edited with `PATCH` like any opening."""
    job = await service.review(
        db,
        scope,
        client_ip(request),
        job_id,
        body.fields(),
        free_job_allowance=settings.free_job_allowance,
    )
    return JobResponse.of(job)


@router.get("", responses=problems(401, 422))
async def list_jobs(
    scope: CallerScope,
    status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=MAX_SEARCH_LENGTH)] = None,
    archived: bool = False,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> JobPage:
    """The caller's jobs, newest first.

    `status` and `search` narrow it; `cursor` is the `nextCursor` of the page
    before. Paginated from the first day it exists, because a list endpoint
    that is not is one that works until a customer is successful.

    **`archived` chooses the list rather than filtering it**, and defaults to
    the openings in play. A client that has not heard of archiving keeps getting
    exactly what it got before, which is the point of the default, and
    `?archived=true` is the archive, never a mix of the two.
    """
    page, next_cursor = await service.list_page(
        scope, status=status_filter, search=search, archived=archived, after=cursor, limit=limit
    )
    return JobPage(items=[JobResponse.of(job) for job in page], next_cursor=next_cursor)


@router.get("/{job_id}", responses=problems(401, 404, 422))
async def read_job(scope: CallerScope, job_id: UUID) -> JobResponse:
    """One job of the caller's. 404 for anybody else's, and for one that was
    never created, the two are deliberately the same answer."""
    return JobResponse.of(await service.get(scope, job_id))


@router.put("/{job_id}/jd", responses=problems(401, 403, 404, 409, 413, 422))
async def upload_jd(
    db: Session,
    scope: CallerScope,
    client: RedisClient,
    queue: Queue,
    store: Store,
    request: Request,
    job_id: UUID,
    file: Annotated[UploadFile, File(description="The job description, PDF or .docx")],
) -> JobResponse:
    """Attach the job description document to an opening.

    `PUT`, because a job has at most one of these and sending another replaces
    it, the same request twice leaves the same job, which is what `POST` here
    would not promise.

    The type is decided by reading the file, not by what the client called it.
    413 is listed because a body over the limit is refused before this function
    exists (`app/core/request_limits.py`), and a client should find that in the
    schema rather than in production.

    **An opening with no pasted description takes its text from this file**,
    and the requirements are then read out of it, which is what makes the
    form's "paste the text *or* attach the document" true rather than a
    sentence over two fields that both turn out to be needed.
    """
    job = await service.attach_jd(
        db,
        scope,
        client,
        queue,
        store,
        client_ip(request),
        job_id,
        file_name=file.filename,
        # **One byte past the cap, never the whole file.** Enough for the
        # service to tell a file over `MAX_JD_BYTES` from one at it, and a
        # fifty-megabyte body is never held in memory to be refused.
        data=await file.read(service.MAX_JD_BYTES + 1),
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

    Not recorded in the audit trail, this is the HR looking at their own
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
    never having looked, the status says which.

    409 for an archived or a closed job, the same as editing one.
    """
    job = await service.correct_requirements(
        db, scope, client_ip(request), job_id, body.extracted(), body.role_profile()
    )
    return RequirementsResponse.of(job)


@router.patch("/{job_id}", responses=problems(401, 404, 409, 422, 429))
async def update_job(
    db: Session,
    scope: CallerScope,
    client: RedisClient,
    queue: Queue,
    settings: AppSettings,
    request: Request,
    job_id: UUID,
    body: JobChanges,
) -> JobResponse:
    """Edit an opening, and move it through its life.

    Fields left out are unchanged; an explicit `null` clears an optional one.
    `status` moves the job, forwards only, and 409 when it cannot go where it
    was asked to.

    **A lower bar moves people** (D23): whoever passes now goes on to the
    telephonic round, as if they had passed when they were screened, including
    a candidate the HR rejected who never had an AI call (2026-09-27). Here
    rather than in the jobs service because it is the applications feature's
    rule, and that feature already reads this one, not the other way round.

    **Closing cancels the interview links still working** for its candidates,
    without emailing them; the link's page says the role has been filled.
    Pausing leaves them alone, and the page says hiring is paused. Resuming
    sends a link to whoever reached the telephonic round while it was paused.
    """
    changes = body.changes()
    # Read first: the service takes the status out of `changes` as it moves.
    moving_to = changes.get("status")
    job = await service.update(db, scope, client, queue, client_ip(request), job_id, changes)
    if moving_to == JobStatus.CLOSED:
        # The role is over, so the links its candidates hold stop working.
        await interviews.cancel_for_closed_job(db, scope, settings, job.id)
    if moving_to == JobStatus.OPEN or (
        # AI calls switched on, or their limit raised or lifted (2026-10-02):
        # whoever is waiting in the round without a link is sent one now, as
        # far as the limit allows (`interviews.invite_if_due` checks it).
        ("ai_calls_enabled" in changes and job.ai_calls_enabled) or "ai_call_limit" in changes
    ):
        await _invite_the_round(scope, queue, job)
    if "min_match_percent" in changes:
        # Each candidate a lower bar moves on is sent an interview link (D21).
        moved = await applications.advance_passing(
            db,
            scope,
            job.id,
            had_a_call=lambda application_id: interviews.had_a_call(scope, application_id),
        )
        for application_id in moved:
            queue_interview_invite(queue, scope.hr_user_id, application_id)
    return JobResponse.of(job)


@router.post("/{job_id}/archive", responses=problems(401, 404, 422))
async def archive_job(
    db: Session, scope: CallerScope, request: Request, job_id: UUID
) -> JobResponse:
    """Put an opening away: out of `GET /jobs`, and taking no more changes.

    **This is the closest thing to deleting a job, and it is on purpose.** The
    candidates sent to the opening, their screenings and their files are all
    kept, `applications.job_id` is `ON DELETE RESTRICT` exactly so that tidying
    a list cannot destroy them, and `POST /jobs/{id}/restore` undoes this.

    A verb rather than `DELETE`, because `DELETE` promises something this does
    not do. `GET /jobs/{id}` keeps working, which is what the archive list links
    to, and `GET /jobs?archived=true` is where the opening now appears.

    No 409: archiving one that is already archived is the same job and the same
    answer, so a second click or a retried request is not an error.
    """
    job = await service.archive(db, scope, client_ip(request), job_id)
    return JobResponse.of(job)


@router.post("/{job_id}/restore", responses=problems(401, 404, 422))
async def restore_job(
    db: Session, scope: CallerScope, queue: Queue, request: Request, job_id: UUID
) -> JobResponse:
    """Bring an archived opening back into the list, exactly as it was.

    The status is untouched, a closed job comes back closed. Idempotent for the
    same reason `archive` is. An open one sends a link to whoever reached the
    telephonic round while it was archived.
    """
    job = await service.restore(db, scope, client_ip(request), job_id)
    await _invite_the_round(scope, queue, job)
    return JobResponse.of(job)


async def _invite_the_round(scope: Scope, queue: TaskQueue, job: Job) -> None:
    """Send an interview link to each candidate in this opening's telephonic
    round who never had one, for an opening recruiting again: no link goes out
    while it is paused or archived. Queued, so each is sent once this commits,
    and the task finds any link already sent and does nothing."""
    if job.status != JobStatus.OPEN or job.archived_at is not None:
        return
    invited = interviews.calls_of(scope).invited
    for application_id in await applications.in_round_without_a_link(scope, job.id, invited):
        queue_interview_invite(queue, scope.hr_user_id, application_id)
