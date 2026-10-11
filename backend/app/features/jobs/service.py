"""The rules about job openings, with no idea that HTTP exists."""

import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import Select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import documents, rate_limit
from app.core.countries import INDIA
from app.core.errors import ConflictError, ForbiddenError, NotFoundError, UnprocessableError
from app.core.llm import LlmClient, LlmError, load_prompt
from app.core.ownership import Scope
from app.core.pay import MAX_YEARLY_AMOUNT, SalaryPeriod, yearly
from app.core.queue import TaskQueue
from app.core.storage import ObjectStore
from app.features.audit_logs import service as audit_logs
from app.features.hr_users import service as hr_users
from app.features.hr_users.service import Usage
from app.features.jobs import rate_limit as limits
from app.features.jobs import repository, requirements
from app.features.jobs.model import (
    DEFAULT_MIN_MATCH_PERCENT,
    MAX_DESCRIPTION_LENGTH,
    Job,
    JobStatus,
    RequirementsStatus,
    WorkMode,
)

logger = logging.getLogger(__name__)

# What this event is called in `audit_logs`. Never reword one in use: the trail
# is read by matching on it.
JOB_CREATED = "job.created"
JOB_UPDATED = "job.updated"
JOB_PUBLISHED = "job.published"
JOB_CLOSED = "job.closed"
JOB_PAUSED = "job.paused"
JOB_RESUMED = "job.resumed"
JOB_ARCHIVED = "job.archived"
JOB_RESTORED = "job.restored"
# The HR confirmed the form a draft made from a JD alone was read into.
JOB_REVIEWED = "job.reviewed"
JD_UPLOADED = "job.jd_uploaded"
JD_DOWNLOADED = "job.jd_downloaded"
REQUIREMENTS_CORRECTED = "job.requirements_corrected"

# Not audit actions, nobody did these, the worker did (T13.1). They are log
# events only, which is why they are not written to the trail: an audit row
# answers "who changed this", and the answer here is "the extractor".
REQUIREMENTS_EXTRACTED = "job.requirements_extracted"
REQUIREMENTS_FAILED = "job.requirements_failed"
# The extraction that came back to find the HR had already answered (T13.2).
# Its own event rather than one of the two above, because it is neither: a rate
# of these is people not waiting, which is worth knowing and is not a failure.
REQUIREMENTS_SUPERSEDED = "job.requirements_superseded"

# Where a job can go from where it is. Forwards only, with one exception:
# applications accumulate against an opening, so reopening a closed one makes
# "which round was this" unanswerable, reopening is a new opening. **Pausing is
# not closing** (T36): OPEN and HOLD go back and forth, because a paused round
# is the same round.
TRANSITIONS: dict[str, frozenset[str]] = {
    JobStatus.DRAFT: frozenset({JobStatus.OPEN, JobStatus.CLOSED}),
    JobStatus.OPEN: frozenset({JobStatus.HOLD, JobStatus.CLOSED}),
    JobStatus.HOLD: frozenset({JobStatus.OPEN, JobStatus.CLOSED}),
    JobStatus.CLOSED: frozenset(),
}


# The audit action a move deserves. "Updated" tells nobody that a role went
# live, which is the event somebody will one day need to find.
#
# Keyed by where it went *and* where it came from, because OPEN is reached two
# ways and "published" is only one of them.
def _transition_action(came_from: str, went_to: str) -> str:
    if went_to == JobStatus.CLOSED:
        return JOB_CLOSED
    if went_to == JobStatus.HOLD:
        return JOB_PAUSED
    return JOB_RESUMED if came_from == JobStatus.HOLD else JOB_PUBLISHED


ENTITY = "job"

# The prefix every JD object is stored under. A literal from here, never
# anything a caller sends, and what prod's lifecycle rules match on (T30).
JD_FOLDER = "job-descriptions"

# The most one JD may weigh, the same as one CV (`MAX_CV_BYTES`): both are
# mostly text, and both are parsed in this process, so a file past it is
# refused before the parser ever opens it.
MAX_JD_BYTES = 5 * 1024 * 1024

_UNVERIFIED = "Confirm your email address before creating a job."
_COUNTRY_NOT_OFFERED = (
    "HR Mitra is not available in your country yet. We will reach out to you as soon as it is."
)
_JOB_LIMIT = (
    "You've created all {allowance} openings the free plan includes. "
    "Everything you've already created is still here."
)
_UNVERIFIED_UPLOAD = "Confirm your email address before uploading a job description."
_UNSUPPORTED_FILE = "A job description must be a PDF or a Word (.docx) document."
_EMPTY_FILE = "That file is empty."
_FILE_TOO_LARGE = f"A job description must be at most {MAX_JD_BYTES // (1024 * 1024)} MB."
_NO_JD = "This job has no job description file."
_CLOSED = "This job is closed."
_PUBLISHED = (
    "This opening is published, so its job description and requirements are fixed: every "
    "candidate is judged against the same ones. To change them, close it and create a new "
    "opening."
)
# What a published opening's candidates were judged against (2026-10-02): fixed
# once it takes CVs, so a later edit cannot judge new candidates against a
# different role than the ones already screened. The bar, pay and department
# stay editable: the bar applies to everyone at once, and the rest judge nobody.
FIXED_ONCE_PUBLISHED = frozenset(
    {"title", "description", "location", "work_mode", "country", "experience", "notice_period"}
)
_ARCHIVED = "This job is archived. Restore it to make changes."
_NOT_REVIEWED = "Check and save this opening's details before publishing it."
_ALREADY_REVIEWED = "This opening's details were already saved. Edit the opening instead."
_NO_JD_GIVEN = "Attach the job description, or type a few lines about the role."
_BOTH_GIVEN = "Attach the job description or type it, not both."
# What a draft made from a JD alone is called until the JD names the role.
DRAFT_TITLE = "New opening"
# What the currency and the legacy LPA pair follow (`repository.keep_pay_in_step`).
SALARY_FIELDS = frozenset({"salary_min", "salary_max", "salary_period", "country"})


async def create(
    db: AsyncSession,
    scope: Scope,
    queue: TaskQueue,
    ip: str,
    *,
    title: str,
    description: str,
    department: str,
    location: str,
    work_mode: WorkMode,
    salary_min: int,
    salary_max: int,
    salary_period: SalaryPeriod,
    experience: str | None,
    notice_period: str | None,
    free_job_allowance: int,
    min_match_percent: int = DEFAULT_MIN_MATCH_PERCENT,
    max_hike_percent: int | None = None,
    ai_calls_enabled: bool = True,
    country: str = INDIA,
    needs_work_rights: bool = False,
    sponsors_visa: bool = False,
) -> Job:
    """Open a job, as a draft.

    **Refused past the free plan's openings** (`FREE_JOB_ALLOWANCE`), counted
    over every opening the HR has made, so archiving one frees nothing.

    `description` may be empty: the JD arrives either as pasted text here or as
    a file on `attach_jd`, and the file is a second request. The one that
    brings the text is the one that queues the extraction.

    **Refused until the address is confirmed** (D4). Signup is open, so an
    unverified account is somebody who typed an address, not somebody who has
    one, and everything a job leads to costs money or reaches a candidate.
    403 rather than 404: the caller is who they say they are, they simply may
    not do this yet, and hiding that would leave them with nothing to fix.
    """
    if not await hr_users.has_verified_email(db, scope.hr_user_id):
        raise ForbiddenError(_UNVERIFIED, code="EMAIL_NOT_VERIFIED")
    if not await hr_users.can_open_jobs(db, scope.hr_user_id):
        raise ForbiddenError(_COUNTRY_NOT_OFFERED, code="COUNTRY_NOT_OFFERED")
    # Claimed rather than counted, so two creates at once cannot both fit.
    if not await hr_users.claim(db, scope.hr_user_id, Usage.JOBS, 1, free_job_allowance):
        raise ForbiddenError(
            _JOB_LIMIT.format(allowance=free_job_allowance), code="FREE_JOB_LIMIT_REACHED"
        )

    job = await repository.insert(
        scope,
        title=title,
        description=description,
        # A new opening is always a draft, the only button on the form says
        # so. Publishing one is a change to a job that already exists.
        status=JobStatus.DRAFT,
        department=department,
        location=location,
        work_mode=work_mode,
        country=country,
        salary_min=salary_min,
        salary_max=salary_max,
        salary_period=salary_period,
        experience=experience,
        notice_period=notice_period,
        min_match_percent=min_match_percent,
        max_hike_percent=max_hike_percent,
        ai_calls_enabled=ai_calls_enabled,
        needs_work_rights=needs_work_rights,
        sponsors_visa=sponsors_visa,
    )

    # The caller's transaction: the row and the record of it being written
    # commit together, or neither does.
    await audit_logs.record(
        db,
        action=JOB_CREATED,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=job.id,
    )
    # Ids, never the title: a job title names the role a real company is
    # hiring for, and logs are not the place for a customer's business.
    logger.info(
        "job created",
        extra={"event": JOB_CREATED, "hrUserId": str(scope.hr_user_id), "jobId": str(job.id)},
    )
    # Only when there is something to read. An opening created with the JD as a
    # file instead has an empty description, and `attach_jd`, which is the
    # request that brings the text, queues the extraction once it has it.
    # Queueing here regardless would hand the model an empty description and
    # flag the job FAILED a second before the file arrived.
    if job.description.strip():
        _queue_extraction(queue, scope, job)
    return job


async def create_draft(
    db: AsyncSession,
    scope: Scope,
    client: Redis,
    queue: TaskQueue,
    store: ObjectStore,
    ip: str,
    *,
    description: str,
    file_name: str | None,
    data: bytes | None,
) -> Job:
    """Open a draft from a job description alone (2026-10-05, JD-first).

    The JD comes as a file or as typed text, one of the two. It is read once
    (the extraction every opening has), and that one call fills in the form
    too (`requirements.form_from_jd`); the HR then checks the form and saves
    it with `review`. **Counted against the free plan only then**: a draft
    the HR walks away from uses up no opening. The model call is on the JD
    meter, so walking away cannot become a way to read JDs without end.
    """
    await rate_limit.guard(client, limits.JD_UPLOAD, hr_user_id=scope.hr_user_id, ip=ip)
    if not await hr_users.has_verified_email(db, scope.hr_user_id):
        raise ForbiddenError(_UNVERIFIED, code="EMAIL_NOT_VERIFIED")
    if not await hr_users.can_open_jobs(db, scope.hr_user_id):
        raise ForbiddenError(_COUNTRY_NOT_OFFERED, code="COUNTRY_NOT_OFFERED")

    typed = description.strip()
    if data is None and not typed:
        raise UnprocessableError(
            _NO_JD_GIVEN,
            code="NO_JOB_DESCRIPTION",
            errors=[{"field": "description", "message": "is empty"}],
        )
    if data is not None and typed:
        raise UnprocessableError(
            _BOTH_GIVEN,
            code="TWO_JOB_DESCRIPTIONS",
            errors=[{"field": "file", "message": "send the file or the text, not both"}],
        )
    content_type = _document_type(data) if data is not None else None

    job = await repository.insert(
        scope,
        title=DRAFT_TITLE,
        description=typed[:MAX_DESCRIPTION_LENGTH],
        status=JobStatus.DRAFT,
        reviewed=False,
    )
    await _record(db, scope, ip, job, JOB_CREATED)
    if data is not None and content_type is not None:
        await _store_jd(queue, scope, store, job, file_name, data, content_type)
        await _record(db, scope, ip, job, JD_UPLOADED)
    else:
        _queue_extraction(queue, scope, job)
    await db.flush()
    return job


async def review(
    db: AsyncSession,
    scope: Scope,
    ip: str,
    job_id: UUID,
    fields: dict[str, Any],
    *,
    free_job_allowance: int,
) -> Job:
    """Save the form of a draft made from a JD alone, as the HR checked it.

    The same fields `create` takes, minus the description, which the draft
    already has. **This is when the opening counts against the free plan**,
    and after it the draft can be published. The form is written into the
    requirements in code (`_write_the_form_in`), no second model call; one
    still being read gets it when the model answers.

    409 for a draft already reviewed (it is edited like any opening after),
    and for one closed or archived; 403 past the free plan's openings.
    """
    job = await get(scope, job_id)
    _must_be_editable(job)
    _must_be_draft(job)
    if job.reviewed_at is not None:
        raise ConflictError(_ALREADY_REVIEWED, code="JOB_ALREADY_REVIEWED")
    _check_band(job, fields)
    if not await hr_users.claim(db, scope.hr_user_id, Usage.JOBS, 1, free_job_allowance):
        raise ForbiddenError(
            _JOB_LIMIT.format(allowance=free_job_allowance), code="FREE_JOB_LIMIT_REACHED"
        )

    for field, value in fields.items():
        setattr(job, field, value)
    repository.keep_pay_in_step(job)
    job.reviewed_at = datetime.now(UTC)
    if job.requirements_status == RequirementsStatus.READY:
        _write_the_form_in(job)
    await _record(db, scope, ip, job, JOB_REVIEWED)
    await db.flush()
    return job


def bars(scope: Scope) -> Select[tuple[UUID, int]]:
    """Every opening's strictness bar, for `applications` to filter with
    (T39.2). A subquery, like `cv_screenings.decided`, so the list stays one
    query however many openings there are."""
    return repository.bars(scope)


def active(scope: Scope) -> Select[tuple[UUID]]:
    """The caller's openings open or on hold and not archived, for
    `applications` to keep only the candidates still waiting on the HR."""
    return repository.active(scope)


def every_bar() -> Select[tuple[UUID, int]]:
    """Every opening's bar across every HR, for the owner's counts (T41)."""
    return repository.every_bar()


async def get(scope: Scope, job_id: UUID) -> Job:
    """One of the caller's jobs.

    **404 for another HR's, exactly as for one that never existed.** The scope
    returns nothing either way, and a 403 here would confirm the id is real,
    turning the detail endpoint into a way to ask which ids exist.
    """
    job = await repository.get_by_id(scope, job_id)
    if job is None:
        raise NotFoundError("No such job.")
    return job


async def by_ids(scope: Scope, job_ids: Collection[UUID]) -> dict[UUID, Job]:
    """The caller's jobs with these ids, keyed by id, what a list of
    candidates across openings needs to say which opening each is in (T37).
    One query however many; an id that is not the caller's is absent."""
    return {job.id: job for job in await repository.by_ids(scope, job_ids)}


async def open_for_matching(scope: Scope) -> Sequence[Job]:
    """The openings a CV uploaded without one may be matched to (T35.1).

    **OPEN only, and not archived** (T36). A draft takes no CVs at all until it
    is published, a paused one takes none until it is resumed, and a closed one
    takes none. Newest
    first, which is also the tie-break: of two openings a CV fits equally, the
    newer is the one being hired for.
    """
    return await repository.recruiting(scope)


async def list_page(
    scope: Scope,
    *,
    status: JobStatus | None,
    search: str | None,
    archived: bool,
    after: UUID | None,
    limit: int,
) -> tuple[Sequence[Job], UUID | None]:
    """A page of the caller's jobs, and the cursor for the next one.

    `archived` chooses which list: the openings in play, or the ones put away.

    Asks for one more row than the page holds. That extra row is never
    returned, it is only how the answer to "is there more?" is obtained
    without counting the whole table to find out.
    """
    found = await repository.list_page(
        scope, status=status, search=search, archived=archived, after=after, limit=limit + 1
    )
    page = found[:limit]
    next_cursor = page[-1].id if len(found) > limit else None
    return page, next_cursor


async def update(
    db: AsyncSession,
    scope: Scope,
    client: Redis,
    queue: TaskQueue,
    ip: str,
    job_id: UUID,
    changes: dict[str, Any],
) -> Job:
    """Apply what the caller sent, and move the job if it asked to.

    Raises `NotFoundError` for a job that is not the caller's, `ConflictError`
    for one that is archived or closed and for a move the job cannot make from
    where it is, and `UnprocessableError` for a pay band the change would leave
    running backwards.

    Everything is checked before anything is applied. Writing an audit row
    flushes the session, so a check made afterwards is a check the database
    reaches first, and a constraint violation is a 500, not the 422 the
    caller should get.

    A changed description is read again (T13.1): the requirements were taken
    out of the old wording, and leaving them would screen CVs against an
    opening that no longer says that. **On the same meter as a JD upload**,
    because it is the same model call, and without one a loop of edits was a
    way to spend on the model without end. 429 past it.

    A changed form field the requirements follow (location, work mode,
    experience, notice period) is written into them **in code**
    (`requirements.apply_form`, 2026-10-05), not by reading the JD again: no
    model call, so no meter.
    """
    job = await get(scope, job_id)
    moving_to = changes.pop("status", None)
    rewritten = "description" in changes and changes["description"] != job.description
    reformed = any(
        field in changes and changes[field] != getattr(job, field)
        for field in requirements.FORM_FIELDS
    )

    if changes or moving_to:
        _must_be_editable(job)
    if FIXED_ONCE_PUBLISHED & {key for key, value in changes.items() if value != getattr(job, key)}:
        _must_be_draft(job)
    if rewritten:
        await rate_limit.guard(client, limits.JD_UPLOAD, hr_user_id=scope.hr_user_id, ip=ip)

    if (
        moving_to is not None
        and moving_to != job.status
        and moving_to not in TRANSITIONS[job.status]
    ):
        # Phrased without an article, so every pair reads correctly, "a open
        # job" is what the obvious wording produces.
        raise ConflictError(
            f"A job cannot go from {job.status.lower()} to {moving_to.lower()}.",
            code="INVALID_STATUS_CHANGE",
        )

    _check_band(job, changes)
    # A draft made from a JD alone is published once its form is checked.
    if moving_to == JobStatus.OPEN and job.reviewed_at is None:
        raise ConflictError(_NOT_REVIEWED, code="JOB_NOT_REVIEWED")

    if moving_to is not None and moving_to != job.status:
        action = _transition_action(job.status, moving_to)
        job.status = moving_to
        await _record(db, scope, ip, job, action)

    if changes:
        for field, value in changes.items():
            setattr(job, field, value)
        if SALARY_FIELDS & changes.keys():
            repository.keep_pay_in_step(job)
        # A rewrite is read again below, and the worker writes the form in
        # after; pending ones get it the same way when the model answers.
        if reformed and not rewritten and job.requirements_status == RequirementsStatus.READY:
            _write_the_form_in(job)
        await _record(db, scope, ip, job, JOB_UPDATED)

    if rewritten:
        # Back to PENDING before the worker has looked, so the screen says the
        # requirements are being read rather than showing the old ones as
        # though they still came from this description.
        job.requirements_status = RequirementsStatus.PENDING
        _queue_extraction(queue, scope, job)

    await db.flush()
    return job


async def archive(db: AsyncSession, scope: Scope, ip: str, job_id: UUID) -> Job:
    """Put an opening away: out of the list, and no longer taking changes.

    **This is what "delete this job" means here.** Nothing is destroyed, the
    candidates sent to it, their screenings and the files all stay exactly where
    they are, which is deliberate rather than a shortcut: `applications.job_id`
    is `ON DELETE RESTRICT` so that removing an opening cannot quietly take
    every CV sent to it, and an HR tidying their list is not asking for that.
    `restore` below undoes this, so the confirmation can honestly say so.

    **Idempotent.** Archiving one that is already archived returns it and writes
    nothing: a second click, or a retry of a request whose response was lost,
    should not put a second line in the HR's own history saying they did it
    twice.

    Works from any status, including CLOSED, closing is about the hiring and
    archiving is about the screen, and the openings most worth putting away are
    exactly the ones that are finished.
    """
    job = await get(scope, job_id)
    if job.archived_at is not None:
        return job

    job.archived_at = datetime.now(UTC)
    await _record(db, scope, ip, job, JOB_ARCHIVED)
    await db.flush()
    return job


async def restore(db: AsyncSession, scope: Scope, ip: str, job_id: UUID) -> Job:
    """Bring an archived opening back into the list, exactly as it was.

    The status is untouched: a closed job archived and restored is a closed job,
    and inventing a move here would be the backwards transition `TRANSITIONS`
    exists to refuse.

    Idempotent for the same reason `archive` is.
    """
    job = await get(scope, job_id)
    if job.archived_at is None:
        return job

    job.archived_at = None
    await _record(db, scope, ip, job, JOB_RESTORED)
    await db.flush()
    return job


async def attach_jd(
    db: AsyncSession,
    scope: Scope,
    client: Redis,
    queue: TaskQueue,
    store: ObjectStore,
    ip: str,
    job_id: UUID,
    *,
    file_name: str | None,
    data: bytes,
) -> Job:
    """Attach the job description document to one of the caller's openings.

    Raises `NotFoundError` for a job that is not theirs, `ConflictError` for one
    that is closed, and `UnprocessableError` for a file that is not a PDF or a
    DOCX or is over `MAX_JD_BYTES`. A body too large to accept at all never
    reaches the application (`app/core/request_limits.py`).

    Everything is checked before anything is written, for the same reason
    `update` is: recording the audit row flushes the session, so a check made
    after it is one the database gets to first.
    """
    # Before the document is read or stored, so a refused caller costs nothing.
    # A JD is read by a model to extract requirements (T13) and, unlike a CV, is
    # not counted against the free allowance, the allowance is per resume.
    await rate_limit.guard(client, limits.JD_UPLOAD, hr_user_id=scope.hr_user_id, ip=ip)

    # Redundant in the sense that creating the job needed a confirmed address
    # too, and verification is never taken away, but this is the other half of
    # what an unproven address must not be able to spend (D4, T06.4), and T14
    # applies the same rule to CVs. A check that cannot fire today is cheaper
    # than noticing it is missing the day it could.
    if not await hr_users.has_verified_email(db, scope.hr_user_id):
        raise ForbiddenError(_UNVERIFIED_UPLOAD, code="EMAIL_NOT_VERIFIED")

    job = await get(scope, job_id)
    _must_be_editable(job)
    _must_be_draft(job)
    content_type = _document_type(data)
    await _store_jd(queue, scope, store, job, file_name, data, content_type)
    await _record(db, scope, ip, job, JD_UPLOADED)
    await db.flush()
    return job


def _document_type(data: bytes) -> str:
    """A JD file's type, read from its bytes, or a 422 saying what is wrong."""
    if not data:
        raise UnprocessableError(
            _EMPTY_FILE,
            code="EMPTY_FILE",
            errors=[{"field": "file", "message": "is empty"}],
        )
    if len(data) > MAX_JD_BYTES:
        raise UnprocessableError(
            _FILE_TOO_LARGE,
            code="FILE_TOO_LARGE",
            errors=[{"field": "file", "message": "is too large"}],
        )

    content_type = documents.document_type(data)
    if content_type is None:
        raise UnprocessableError(
            _UNSUPPORTED_FILE,
            code="UNSUPPORTED_FILE_TYPE",
            errors=[{"field": "file", "message": "must be a PDF or a .docx document"}],
        )
    return content_type


async def _store_jd(
    queue: TaskQueue,
    scope: Scope,
    store: ObjectStore,
    job: Job,
    file_name: str | None,
    data: bytes,
    content_type: str,
) -> None:
    """Keep the JD file on `job`, and read it into the description when the
    job has none yet, which queues the requirements' extraction."""
    # Stored before the row names it. The other order trades an orphan for a
    # broken download: a row pointing at an object that was never written is a
    # job whose JD cannot be opened, while an object nothing points at costs a
    # fraction of a cent until T30 sweeps it up.
    name = await store.put(folder=JD_FOLDER, data=data, content_type=content_type)

    # Replacing a JD leaves the object it replaces where it is, for the same
    # reason: deleting it is T30's job, and it has to do the same for CVs,
    # recordings and transcripts.
    job.jd_storage_uri = name
    job.jd_file_name = documents.clean_file_name(file_name)

    # **The file becomes the description when there is not one already.** The
    # form offers pasting the text *or* attaching the document, and the
    # requirements are read out of `description`, so without this, an opening
    # whose JD is a file would have nothing to screen candidates against.
    # Pasted text wins over a file: somebody who typed it meant it, and a
    # replacement JD uploaded later must not silently rewrite what they wrote.
    if not job.description.strip():
        text = await _read_jd_text(job, data, content_type)
        if text:
            job.description = text[:MAX_DESCRIPTION_LENGTH]
            job.requirements_status = RequirementsStatus.PENDING
            _queue_extraction(queue, scope, job)


async def _read_jd_text(job: Job, data: bytes, content_type: str) -> str:
    """The words in the uploaded job description, or `""` if they cannot be had.

    **Never raises.** The upload itself succeeded, the file is stored and the
    HR can download it, so a document the parser cannot open is a job with no
    extracted requirements, which is a state the screen already shows and the
    HR can answer by writing them out. Failing the request instead would throw
    away a file that is perfectly fine to keep.
    """
    try:
        return (await documents.extract_text(data, content_type)).strip()
    except documents.UnreadableDocument as exc:
        logger.info(
            "could not read the uploaded job description",
            extra={
                "event": REQUIREMENTS_FAILED,
                "hrUserId": str(job.hr_user_id),
                "jobId": str(job.id),
                "reason": exc.reason,
            },
        )
        return ""


async def jd_download_url(
    db: AsyncSession, scope: Scope, store: ObjectStore, ip: str, job_id: UUID
) -> tuple[str, str | None]:
    """A link to one of the caller's job descriptions, and what to call it.

    Raises `NotFoundError` both for a job that is not the caller's and for one of
    theirs that has no file, the first is the ownership rule every read here
    follows, the second is a different answer with the same status, told apart by
    its `code`.

    **Recorded, unlike the other reads.** A list or a detail view is somebody
    looking at their own dashboard; opening a file is the action worth being able
    to account for afterwards, because the link outlives the request and the file
    is the personal data (D9, T30).
    """
    job = await get(scope, job_id)
    if job.jd_storage_uri is None:
        raise NotFoundError(_NO_JD, code="JD_NOT_FOUND")

    url = await store.download_url(name=job.jd_storage_uri, as_file_name=job.jd_file_name)
    await _record(db, scope, ip, job, JD_DOWNLOADED)
    return url, job.jd_file_name


async def extract_requirements(
    db: AsyncSession, scope: Scope, llm: LlmClient, job_id: UUID
) -> None:
    """Read the requirements out of this job's description and store them.

    Called on the worker, never in a request: it waits on a model. Nothing is
    raised for the HR to see, because there is nobody there to see it, what
    this leaves behind is `requirements_status`, which is what T13.3 shows and
    what tells the HR whether to write the requirements themselves.

    **A job that is gone is not an error.** A task outlives the row it is about
    when an account is closed or a description is edited twice, and the scope
    answers `None` for another HR's job exactly as for one that never existed,
    so this cannot be pointed at somebody else's opening either.

    **A model that fails leaves the old requirements alone.** Half an answer is
    never written: either the whole list replaces what was there or nothing
    does. On a first extraction that means the column stays empty and the job
    is flagged FAILED, which is the state the HR is meant to find; on a
    re-extraction it means a correction they made by hand (T13.2) survives a
    model that was briefly unavailable.

    **And a correction made while this was waiting wins**, which is what
    `_still_waiting` is for: the call takes seconds, and the HR may spend them
    writing the requirements themselves rather than watching. Theirs is the
    answer somebody checked.

    `LlmError` is not re-raised, so the queue does not retry: the SDK has
    already retried the failures worth retrying inside that one call
    (`app/core/llm.py`), and what is left is answered by the HR editing the
    description or writing the requirements themselves, both of which queue a
    fresh attempt. `PromptNotFoundError` is left to propagate: a prompt missing
    from the release is not something this job can recover from.
    """
    job = await repository.get_by_id(scope, job_id)
    if job is None:
        logger.info(
            "no job to read requirements from",
            extra={
                "event": REQUIREMENTS_FAILED,
                "hrUserId": str(scope.hr_user_id),
                "jobId": str(job_id),
            },
        )
        return

    prompt = load_prompt(requirements.PROMPT_NAME, requirements.PROMPT_VERSION)
    try:
        completion = await llm.complete(
            prompt=requirements.render(
                prompt.text,
                # A draft's placeholder is not a title: the model copies it.
                title="" if job.title == DRAFT_TITLE else job.title,
                description=job.description,
                form=requirements.form_details(
                    location=job.location,
                    work_mode=job.work_mode,
                    experience=job.experience,
                    notice_period=job.notice_period,
                ),
            ),
            prompt_version=prompt.version,
            expecting=requirements.ExtractedRequirements,
            reasoning_effort=requirements.REASONING_EFFORT,
        )
    except LlmError as exc:
        if await _still_waiting(db, scope, job):
            job.requirements_status = RequirementsStatus.FAILED
            # The type and nothing else: the message can quote the description
            # back, which is the customer's own business (see `_log_usage`).
            logger.warning(
                "could not read requirements from the description",
                extra={
                    "event": REQUIREMENTS_FAILED,
                    "hrUserId": str(scope.hr_user_id),
                    "jobId": str(job.id),
                    "cause": type(exc).__name__,
                },
            )
        return

    if await _still_waiting(db, scope, job):
        job.requirements = requirements.usable(completion.content)
        job.profile = requirements.usable_profile(completion.content.profile)
        if job.reviewed_at is None:
            _fill_the_draft(job, completion.content.posting)
        # The form as it is now, which may have changed while the model read.
        _write_the_form_in(job)
        job.requirements_status = RequirementsStatus.READY
        # The count, never the requirements: they are the customer's hiring brief.
        logger.info(
            "requirements read from the description",
            extra={
                "event": REQUIREMENTS_EXTRACTED,
                "hrUserId": str(scope.hr_user_id),
                "jobId": str(job.id),
                "requirements": len(job.requirements),
                "model": completion.model_name,
                "promptVersion": completion.prompt_version,
            },
        )


async def correct_requirements(
    db: AsyncSession,
    scope: Scope,
    ip: str,
    job_id: UUID,
    corrected: requirements.ExtractedRequirements,
    profile: requirements.RoleProfile | None = None,
) -> Job:
    """Replace what a job asks for with what the HR says it asks for.

    Raises `NotFoundError` for a job that is not the caller's and
    `ConflictError` for one that is archived or closed, the same two answers
    editing a job gives, for the same reasons.

    The list goes through `usable()`, the funnel a model's answer goes through,
    so the column holds one shape whoever wrote it. READY afterwards whatever
    it was before: a list somebody checked is the strongest state these can be
    in, and it is what stops an extraction still in flight from overwriting it.
    """
    job = await get(scope, job_id)
    _must_be_editable(job)
    _must_be_draft(job)

    job.requirements = requirements.usable(corrected)
    if profile is not None:
        # Left out of the request, the profile read from the JD stays.
        job.profile = requirements.usable_profile(profile)
    job.requirements_status = RequirementsStatus.READY
    await _record(db, scope, ip, job, REQUIREMENTS_CORRECTED)
    await db.flush()
    return job


async def _still_waiting(db: AsyncSession, scope: Scope, job: Job) -> bool:
    """Is this job still waiting for requirements, now that the model has answered?

    The row is read again because the answer took seconds, and the copy loaded
    before the call cannot know what happened during it. PENDING means nobody
    has settled these, so the extraction may write; anything else means the HR
    did (T13.2), and their list is not something to overwrite with one nobody
    has read.

    A window of microseconds remains between this read and the write that
    follows, and it is left there: closing it needs a conditional UPDATE, which
    `Scope` deliberately has no way to express, and what fits in it is a
    correction saved in the same instant the model answered.
    """
    await db.refresh(job)
    if job.requirements_status == RequirementsStatus.PENDING:
        return True

    logger.info(
        "requirements were settled while the model was answering",
        extra={
            "event": REQUIREMENTS_SUPERSEDED,
            "hrUserId": str(scope.hr_user_id),
            "jobId": str(job.id),
            "requirementsStatus": job.requirements_status,
        },
    )
    return False


def _fill_the_draft(job: Job, posting: requirements.PostingDetails) -> None:
    """A draft made from a JD alone, filled in with what the JD states
    (`requirements.form_from_jd`), for the HR to check: only fields still
    empty, so nothing the HR already typed is overwritten. A country the JD
    names that is not offered is kept apart (`unoffered_country`)."""
    for field, value in requirements.form_from_jd(
        posting, job.requirements or [], job.profile
    ).items():
        current = getattr(job, field)
        if current is None or (field == "title" and current == DRAFT_TITLE):
            setattr(job, field, value)
    job.unoffered_country = requirements.unoffered_country(posting)
    repository.keep_pay_in_step(job)


def _write_the_form_in(job: Job) -> None:
    """The opening's form written into its requirements and profile
    (`requirements.apply_form`): the form wins over the description."""
    job.requirements, job.profile = requirements.apply_form(
        job.requirements or [],
        job.profile,
        location=job.location,
        work_mode=job.work_mode,
        experience=job.experience,
        notice_period=job.notice_period,
    )


def _queue_extraction(queue: TaskQueue, scope: Scope, job: Job) -> None:
    """Ask the worker to read this job's description.

    Sent after the response, so the worker cannot look for the job before the
    transaction that wrote it commits, `TaskQueue` says why. The ids go as
    strings because that is what survives the trip through Redis.
    """
    queue.enqueue(
        requirements.EXTRACTION_TASK, job_id=str(job.id), hr_user_id=str(scope.hr_user_id)
    )


def _must_be_editable(job: Job) -> None:
    """Refuse a change to an opening that no longer takes them, and say which
    kind of "no longer" this is.

    Archived first, because it is the one the HR can undo in a click, being
    told "this job is closed" about a job they archived a minute ago sends them
    looking for the wrong thing.
    """
    if job.archived_at is not None:
        raise ConflictError(_ARCHIVED, code="JOB_ARCHIVED")
    if job.status == JobStatus.CLOSED:
        # A closed opening is a record of what happened, not a draft to revise.
        raise ConflictError(_CLOSED, code="JOB_CLOSED")


def _must_be_draft(job: Job) -> None:
    """Refuse a change to what a published opening's candidates are judged
    against: the description, the JD, the requirements and the role's facts
    (`FIXED_ONCE_PUBLISHED`)."""
    if job.status != JobStatus.DRAFT:
        raise ConflictError(_PUBLISHED, code="JOB_PUBLISHED")


def _check_band(job: Job, changes: dict[str, Any]) -> None:
    """The gap a partial update opens: each end is valid on its own, and a
    change to one of them can leave the pair inverted.

    Checked against what the row *will* hold, not what was sent, because a
    request that lowers only the maximum sends nothing wrong at all.
    """
    minimum = changes.get("salary_min", job.salary_min)
    maximum = changes.get("salary_max", job.salary_max)
    period = changes.get("salary_period", job.salary_period)
    if minimum is not None and maximum is not None and maximum < minimum:
        raise UnprocessableError(
            "The maximum salary must be at least the minimum.",
            errors=[{"field": "salaryMax", "message": "must be at least the minimum salary"}],
        )
    # A band and a period that each pass alone can still say ₹9 crore a month.
    if maximum is not None and period is not None and yearly(maximum, period) > MAX_YEARLY_AMOUNT:
        raise UnprocessableError(
            "The salary is higher than any opening pays.",
            errors=[{"field": "salaryMax", "message": "must be at most 99,999,000 a year"}],
        )
    # Amounts with no period, or a period with no amounts, mean nothing.
    if (maximum is None) != (period is None):
        raise UnprocessableError(
            "A salary needs both the amounts and whether they are a month or a year.",
            errors=[{"field": "salaryPeriod", "message": "must be sent with the amounts"}],
        )


async def _record(db: AsyncSession, scope: Scope, ip: str, job: Job, action: str) -> None:
    await audit_logs.record(
        db,
        action=action,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=job.id,
    )
    logger.info(
        action.replace(".", " "),
        extra={"event": action, "hrUserId": str(scope.hr_user_id), "jobId": str(job.id)},
    )


@dataclass(frozen=True, slots=True)
class Openings:
    """How many openings the product has, by status, for the owner (T41)."""

    total: int
    # Every status, with a zero for one nobody's opening is in.
    by_status: dict[JobStatus, int]
    # On top of any status (T36), so counted separately rather than as one.
    archived: int


async def own_counts(scope: Scope) -> tuple[int, int]:
    """How many openings the caller has, and how many are open now."""
    counts = await repository.own_counts(scope)
    return counts["total"], counts["open"]


async def openings(db: AsyncSession) -> Openings:
    """Counted across every HR, the owner's question, never an HR's."""
    found = {
        status: (total, archived) for status, total, archived in await repository.status_counts(db)
    }
    by_status = {status: found.get(status, (0, 0))[0] for status in JobStatus}
    return Openings(
        total=sum(by_status.values()),
        by_status=by_status,
        archived=sum(archived for _, archived in found.values()),
    )


async def jds_per_unoffered_country(db: AsyncSession) -> dict[str, int]:
    """JDs that named a country no opening can be in yet, per country, every
    HR's, for the owner (2026-10-11)."""
    return await repository.unoffered_country_counts(db)


async def openings_per_hr(db: AsyncSession, hr_user_ids: Collection[UUID]) -> dict[UUID, int]:
    """Each of these HRs' number of openings, zero included. For the owner (T41)."""
    found = await repository.counts_per_owner(db, hr_user_ids)
    return {hr_user_id: found.get(hr_user_id, 0) for hr_user_id in hr_user_ids}
