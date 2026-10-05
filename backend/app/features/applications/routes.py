"""The `/jobs/{job_id}/applications` endpoints. Wiring only, no rules live here."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, app_settings
from app.core.db import db_session, session_factory
from app.core.http import client_ip
from app.core.llm import Llm
from app.core.openapi import problems
from app.core.ownership import CallerScope, Scope
from app.core.queue import Queue
from app.core.redis import redis_client
from app.core.storage import Store
from app.features.applications import service
from app.features.applications.model import ApplicationStatus, AttentionPile
from app.features.applications.resource import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    MAX_SEARCH_LENGTH,
    ApplicationDetailResponse,
    ApplicationPage,
    ApplicationStats,
    ApplicationSummary,
    AttentionCounts,
    CandidateErasure,
    CandidatePageResponse,
    CvDownload,
    ErasureResult,
    HrDecision,
    ProgressResponse,
    SortOrder,
    TotalsResponse,
    UploadResult,
)
from app.features.applications.service import Filters, HrVerdict, InterviewSets, Narrowing
from app.features.interviews import service as interviews
from app.features.interviews.names import queue_interview_invite
from app.features.interviews.service import Narrowing as InterviewNarrowing

# A sub-resource of the opening, which is what the repo's convention for a file
# is (T09.2) and what `docs/database-schema.md` describes. Its own router rather
# than a handful of paths on the jobs one, because the feature owns its own
# folder, `main.py` is where the two are mounted side by side.
router = APIRouter(prefix="/jobs/{job_id}/applications", tags=["applications"])

# A second router, because an application has two addresses and only one of
# them is a sub-resource of the opening. Uploading and listing are things you
# do *to a job*; everything about one application already has its own id and
# does not need the job's to be found, which is what `docs/database-schema.md`
# describes and what T19.1's `GET /applications/{id}` will use.
application_router = APIRouter(prefix="/applications", tags=["applications"])

# **Its own prefix, not a path under `/applications`.** What is erased is a
# person, across every application of theirs, and a literal segment beside
# `/applications/{application_id}` would be one rename away from being read as
# an id.
candidate_router = APIRouter(prefix="/candidates", tags=["candidates"])

Session = Annotated[AsyncSession, Depends(db_session)]
# For the free plan's claim, which commits on its own so the lock it takes is
# not held for the length of an upload (`service._claim_allowance`).
SessionFactory = Annotated[async_sessionmaker[AsyncSession], Depends(session_factory)]
RedisClient = Annotated[Redis, Depends(redis_client)]
AppSettings = Annotated[Settings, Depends(app_settings)]


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    responses=problems(401, 403, 404, 409, 413, 422),
)
async def upload_cvs(
    db: Session,
    scope: CallerScope,
    client: RedisClient,
    store: Store,
    queue: Queue,
    claims: SessionFactory,
    settings: AppSettings,
    request: Request,
    job_id: UUID,
    files: Annotated[list[UploadFile], File(description="The CVs, PDF or .docx")],
) -> UploadResult:
    """Send a batch of CVs to an opening.

    **202, not 201.** The request stores the files and writes a row for each,
    then answers, the screening they are for happens on the worker afterwards,
    and the rows move on their own. A client watches them through
    `GET /jobs/{job_id}/applications` (T14.2) rather than by holding this
    request open.

    One status whatever the mix: what happened to each file is in the body, and
    a batch of a hundred CVs with one PNG in it is not a failed request. The
    refusals that *are* the request's, no files, too many, an opening that is
    not the caller's or is archived or closed, an exhausted free allowance, come back as
    problem documents.

    413 is listed because a body over the limit is refused before this function
    exists (`app/core/request_limits.py`), and a client should find that in the
    schema rather than in production.
    """
    accepted, rejected = await service.upload_cvs(
        db,
        scope,
        client,
        store,
        queue,
        claims,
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


@router.get("/stats", responses=problems(401, 404, 422))
async def application_stats(scope: CallerScope, job_id: UUID) -> ApplicationStats:
    """How this opening's CVs are doing, over the whole opening.

    Its own endpoint rather than a field on the list, because the two answer
    different questions and are asked at different times: the list is a page
    that a filter narrows, and these are the numbers the filter is *chosen*
    from. Putting them on the list would also mean recounting the opening on
    every poll of it (T14.4).

    Not audited, like the list it sits above: an HR looking at their own
    dashboard is not an action a trail is kept for.
    """
    return ApplicationStats.of(
        await service.stats(scope, job_id, calls=interviews.calls_of(scope)),
        ai_calls_used=await interviews.calls_used_for(scope, job_id),
    )


@router.get("", responses=problems(401, 404, 422))
async def list_applications(
    scope: CallerScope,
    job_id: UUID,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    decision: Narrowing | None = None,
    application_status: Annotated[ApplicationStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=MAX_SEARCH_LENGTH)] = None,
    sort: SortOrder = SortOrder.NEWEST,
) -> ApplicationPage:
    """The CVs sent to one of the caller's openings, newest first.

    `cursor` is the `nextCursor` of the page before. Paginated from the first
    day it exists, because one upload is a hundred rows.

    **Narrowing happens here, not in the browser** (T20.1). `decision` is what
    the engine concluded, including `PENDING`, which is the absence of one,
    and `status` is how far the CV has got or what the HR decided about it;
    they are different questions and both get asked. `search` matches the
    candidate, the file name or a parsed skill. Every filter combines with AND,
    which is what a person means when they tick two boxes.

    **The filters travel with the cursor.** A cursor is a position in *this*
    query, so a page fetched with different filters is a different sequence,
    a client that changes one must start again from no cursor, which is what
    the UI does when a filter changes (T20.2).

    **This is what a screen polls** while a batch is being screened (T14.4), so
    it is deliberately cheap: three queries whatever the page size, the
    opening, the page, its decisions, and none of the CV text or parsed data,
    which are the detail page's (T19).

    Not recorded in the audit trail: this is the HR looking at their own
    dashboard, the same as listing jobs. Opening a *file* is the action worth
    accounting for, and that is a different endpoint.
    """
    page, screenings, next_cursor = await service.list_page(
        scope,
        job_id,
        after=cursor,
        limit=limit,
        filters=Filters(decision=decision, status=application_status, search=search),
        oldest_first=sort is SortOrder.OLDEST,
    )
    return ApplicationPage(
        items=[
            ApplicationSummary.of(application, screenings.get(application.id))
            for application in page
        ],
        next_cursor=next_cursor,
    )


@application_router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    responses=problems(401, 403, 409, 413, 422),
)
async def upload_cvs_without_opening(
    db: Session,
    scope: CallerScope,
    client: RedisClient,
    store: Store,
    queue: Queue,
    claims: SessionFactory,
    settings: AppSettings,
    request: Request,
    files: Annotated[list[UploadFile], File(description="The CVs, PDF or .docx")],
) -> UploadResult:
    """Send a batch of CVs without choosing an opening (T35.1).

    What the jobs list uploads. Each CV is matched on the worker to the
    opening it fits best and then screened against it, exactly as if it had
    been sent there; one that fits none is kept, and listed by
    `GET /applications?opening=none`. Otherwise the same as uploading to an
    opening, the same limits, the same allowance, the same per-file answers.

    **409 `NO_OPEN_JOBS` when none of the caller's openings is recruiting**:
    there would be nothing to place any of them in.
    """
    accepted, rejected = await service.upload_cvs(
        db,
        scope,
        client,
        store,
        queue,
        claims,
        client_ip(request),
        None,
        files=list(files),
        free_cv_allowance=settings.free_cv_allowance,
    )
    return UploadResult.of(accepted, rejected)


# Before `/{application_id}`, so the two never meet: FastAPI matches paths in
# the order they are registered.
@application_router.get("", responses=problems(401, 404, 422))
async def list_candidates(
    scope: CallerScope,
    opening: Annotated[
        UUID | Literal["none"] | None,
        Query(description="One opening's id, or `none` for the CVs that matched no opening"),
    ] = None,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    decision: Narrowing | None = None,
    application_status: Annotated[ApplicationStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=MAX_SEARCH_LENGTH)] = None,
    interview: InterviewNarrowing | None = None,
    active: Annotated[
        bool,
        Query(description="Only openings open or on hold and not archived, and CVs in none"),
    ] = False,
    undone: Annotated[
        AttentionPile | None,
        Query(description="Leave out the candidates marked done in this overview pile"),
    ] = None,
    sort: SortOrder = SortOrder.NEWEST,
) -> CandidatePageResponse:
    """Every candidate of the caller's, across every opening, newest first (T37).

    Each row says which opening it is in, `job` is null for a CV sent from the
    jobs list that matched none (T35.1). `opening` narrows to one opening (404
    if it is not the caller's) or to `none`; `decision`, `status`, `search`
    and `sort` are an opening's own list's, and combine with it and each other
    by AND. `interview` narrows to the telephonic round's UNSURE calls, its
    expired links, or its candidates never sent a link (NO_LINK). `active`
    leaves out closed and archived openings, and `undone` the candidates
    marked done in one pile, as the overview's counts do.

    Not audited, like every list: an HR looking at their own dashboard.
    """
    page = await service.list_across_openings(
        scope,
        opening=opening,
        after=cursor,
        limit=limit,
        filters=Filters(
            decision=decision,
            status=application_status,
            search=search,
            interviewed=(
                interviews.narrowed_to(scope, interview)
                if interview and interview is not InterviewNarrowing.NO_LINK
                else None
            ),
            never_invited=(
                interviews.ever_invited(scope) if interview is InterviewNarrowing.NO_LINK else None
            ),
            active=active,
            undone=undone,
        ),
        oldest_first=sort is SortOrder.OLDEST,
    )
    return CandidatePageResponse.of(page)


@application_router.get("/totals", responses=problems(401))
async def totals(scope: CallerScope) -> TotalsResponse:
    """Everything the HR has done here, for their profile: openings, CVs,
    passes, phone screens taken and shortlisted. Not audited, like the lists."""
    return TotalsResponse.of(
        await service.totals(scope, attended=interviews.calls_of(scope).attended)
    )


@application_router.get("/progress", responses=problems(401, 422))
async def progress(
    scope: CallerScope,
    ids: Annotated[
        list[UUID],
        Query(min_length=1, max_length=service.MAX_CV_FILES, description="The batch's ids"),
    ],
) -> ProgressResponse:
    """How many CVs of one uploaded batch the worker has finished with, for the
    upload card's spinner. `ids` are the `applicationId`s the upload answered
    with, at most one batch. Cheap on purpose, a screen polls it while the
    batch is read. Not audited, like the lists."""
    return ProgressResponse.of(await service.progress(scope, ids))


@application_router.get("/attention", responses=problems(401))
async def attention(scope: CallerScope) -> AttentionCounts:
    """What is waiting on the HR across every opening still in use, for the
    overview: open or on hold and not archived.

    **Exact, and each the size of a list**: every count is what
    `GET /applications?active=true&undone=<pile>` answers under the same
    filter, so a card and the list it links to agree. Leaves out the
    candidates the HR marked done in each pile. Not audited, like the lists.
    """
    return AttentionCounts.of(await service.attention(scope, _interview_sets(scope)))


@application_router.post(
    "/attention/{pile}/done",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=problems(401, 422),
)
async def mark_attention_done(scope: CallerScope, pile: AttentionPile) -> None:
    """The HR has dealt with one of the overview's piles: everyone in it now
    stops counting there, until they move into another pile. The candidates
    themselves are not moved. Not audited, like the lists it narrows."""
    await service.mark_done(scope, pile, _interview_sets(scope))


def _interview_sets(scope: Scope) -> InterviewSets:
    return InterviewSets(
        unsure=interviews.narrowed_to(scope, InterviewNarrowing.UNSURE),
        expired=interviews.narrowed_to(scope, InterviewNarrowing.EXPIRED),
        invited=interviews.ever_invited(scope),
    )


@application_router.post(
    "/{application_id}/screening/retry",
    status_code=status.HTTP_202_ACCEPTED,
    responses=problems(401, 403, 404, 409, 422),
)
async def retry_screening(
    db: Session,
    scope: CallerScope,
    client: RedisClient,
    queue: Queue,
    settings: AppSettings,
    request: Request,
    application_id: UUID,
) -> ApplicationSummary:
    """Screen this CV again, from the beginning.

    **202, like the upload**: the request puts the CV back in the queue and
    answers, and the worker does the work. The row comes back as it now stands
    so a screen can show it moving without waiting for its next poll.

    The previous screening is kept, `cv_screenings` is append-only, so the
    old decision stays readable beside the new one.

    403 `FREE_ALLOWANCE_EXHAUSTED` for a CV whose credit was given back (it
    could not be read) when no free CVs are left. 409 for a CV already being
    screened, and for one the HR has already shortlisted or rejected:
    `status` carries both the pipeline's state and the person's verdict, and
    starting again would erase the second.
    """
    application = await service.retry_screening(
        db,
        scope,
        client,
        queue,
        client_ip(request),
        application_id,
        free_cv_allowance=settings.free_cv_allowance,
    )
    # The decision on it is still the *previous* one until the worker writes a
    # new row, which is the truth and is what the list would show anyway.
    standings = await service.standings_of(scope, [application])
    return ApplicationSummary.of(application, standings.get(application.id))


@application_router.get("/{application_id}", responses=problems(401, 404, 422))
async def read_application(scope: CallerScope, application_id: UUID) -> ApplicationDetailResponse:
    """One CV, everything a person needs to decide about it.

    The candidate as the CV described them, the decision that stands and every
    one before it, a retry keeps the old row (T17.4), and a changed answer is
    only visible if both are shown.

    **The file is not in here.** A signed URL lasts fifteen minutes and a page
    can sit open far longer, so one minted here would be a download button that
    quietly stops working; `/cv` below mints one when it is asked for.

    404 both for another HR's application and for one that never existed, the
    same answer on purpose, so guessing an id cannot be used to find out which
    ones are real.
    """
    return ApplicationDetailResponse.of(await service.detail(scope, application_id))


@application_router.delete(
    "/{application_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=problems(401, 404, 409, 422),
)
async def delete_application(
    db: Session, scope: CallerScope, store: Store, request: Request, application_id: UUID
) -> None:
    """Delete one candidate from their opening: the CV, the screening, any
    interview recording and photos, and the row itself. Credits already spent
    on them are not given back."""
    await service.delete_application(
        db,
        scope,
        store,
        client_ip(request),
        application_id,
        also_forget=lambda ids: interviews.forget_for(db, store, ids),
    )


@application_router.get("/{application_id}/cv", responses=problems(401, 404, 422))
async def download_cv(
    db: Session, scope: CallerScope, store: Store, request: Request, application_id: UUID
) -> CvDownload:
    """A short-lived link to this candidate's CV.

    **Recorded, unlike the reads around it.** A list or a detail view is
    somebody looking at their own dashboard; opening the file is the action
    worth being able to account for afterwards, because the link outlives the
    request and the CV is the personal data this product holds (D9, T30).

    JSON rather than a 302, for the reason the job description download is the
    same (T09.2c): a browser or extension that prefetches links would otherwise
    record downloads nobody performed, and a trail with invented entries in it
    is worse than none.
    """
    url, file_name = await service.cv_download_url(
        db, scope, store, client_ip(request), application_id
    )
    return CvDownload(url=url, file_name=file_name)


@application_router.put("/{application_id}/decision", responses=problems(401, 404, 409, 422))
async def decide_about_candidate(
    db: Session,
    scope: CallerScope,
    queue: Queue,
    request: Request,
    application_id: UUID,
    body: HrDecision,
) -> ApplicationDetailResponse:
    """Move this candidate to interview, or reject them. Also the HR
    overruling the AI: a CV it rejected into the telephonic round, or a
    candidate its interview rejected to shortlisted (2026-09-29).

    `PUT`, because the body is the whole decision: sending it twice leaves the
    same candidate in the same place, which is what a button a flaky connection
    retries needs and what `POST` here would not promise.

    **409 `ALREADY_SCREENING` while the CV is still being screened**, there is
    nothing on the page to decide from yet.

    **409 when the row has changed since the caller read it.** The same HR may
    have this candidate open in two tabs, and the second one being told is the
    whole reason `expectedUpdatedAt` is in the body, without it that decision
    would overwrite the first with nothing to show it happened.

    Answers the application as it now stands, history included, so the page
    that made the decision does not need a second request to show it.
    """
    # Out of the telephonic round only once the AI interview has a result
    # (D21), or before its link was used, which cancels it (2026-09-29).
    # Asked of that feature here, because it reads this one.
    if body.decision in (HrVerdict.SHORTLISTED, HrVerdict.REJECTED):
        await interviews.clear_for_decision(db, scope, application_id)
    # Shortlisting a candidate the AI interview rejected is an override
    # (2026-09-29), and only that feature knows whether it did.
    rejected_by_call = body.decision == HrVerdict.SHORTLISTED and (
        await interviews.rejected_by_call(scope, application_id)
    )
    detail = await service.decide(
        db,
        scope,
        client_ip(request),
        application_id,
        verdict=body.decision,
        expected_updated_at=body.expected_updated_at,
        rejected_by_call=rejected_by_call,
    )
    # Into the telephonic round means an interview link (D21), sent by the
    # worker once this has committed, so it is never about a move rolled back.
    if body.decision == HrVerdict.TELEPHONIC_ROUND:
        queue_interview_invite(queue, scope.hr_user_id, application_id)
    return ApplicationDetailResponse.of(detail)


@application_router.post(
    "/{application_id}/prescreen-questions",
    responses=problems(401, 403, 404, 409, 422, 429, 503),
)
async def write_prescreen_questions(
    db: Session,
    scope: CallerScope,
    client: RedisClient,
    llm: Llm,
    request: Request,
    application_id: UUID,
) -> ApplicationDetailResponse:
    """Write the questions for a first call with this candidate.

    **The HR waits on this one**: it asks the model in the request and answers
    in seconds, rather than queueing work and making the page poll for it.
    Asking again writes a new set over the old one.

    Answers the application as it now stands, questions included, so the page
    that asked needs no second request.

    409 while the CV is still being screened, and for one in no opening or with
    no text to write from; 503 when the model does not answer, with nothing
    written, pressing the button again is the whole of what to do.
    """
    detail = await service.write_prescreen_questions(
        db, scope, client, llm, client_ip(request), application_id
    )
    return ApplicationDetailResponse.of(detail)


@candidate_router.post("/erasure", responses=problems(401, 422))
async def erase_candidate(
    db: Session,
    scope: CallerScope,
    store: Store,
    request: Request,
    body: CandidateErasure,
) -> ErasureResult:
    """Remove one candidate from everything the caller holds (T30.2).

    **`POST`, not `DELETE`.** The identifier is the person's own address, and a
    `DELETE` would have to carry it in the URL, the one part of a request that
    reaches an access log, a proxy and a browser's history. What is created here
    is the erasure, and what comes back is what it removed.

    **The same answer whether anybody matched.** Zero is a real result; a 404
    would make this a way to ask whether a given person has ever applied to this
    HR, which is precisely the question an erasure endpoint must not answer.

    Their applications go, and the screenings quoting their CV go with them by
    cascade. What survives is the audit trail, one entry per application,
    carrying an id and nothing about who it was for, because a record of a
    deletion that named the person would defeat the deletion.
    """
    return ErasureResult.of(
        await service.erase_candidate(
            db,
            scope,
            store,
            client_ip(request),
            email=body.email,
            phone=body.phone_number,
            also_forget=lambda ids: interviews.forget_for(db, store, ids),
        )
    )
