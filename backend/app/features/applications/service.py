"""The rules about CVs sent to an opening, with no idea that HTTP exists."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import documents
from app.core.documents import IncomingFile
from app.core.errors import ConflictError, ForbiddenError, UnprocessableError
from app.core.ownership import Scope
from app.core.queue import TaskQueue
from app.core.storage import ObjectStore
from app.features.applications import repository, screening
from app.features.applications.model import Application
from app.features.applications.screening import application_labels
from app.features.audit_logs import service as audit_logs
from app.features.cv_screenings import service as cv_screenings
from app.features.hr_users import service as hr_users
from app.features.jobs import service as jobs
from app.features.jobs.model import JobStatus

logger = logging.getLogger(__name__)

# What this event is called in `audit_logs`. Never reword one in use: the trail
# is read by matching on it.
CV_UPLOADED = "application.cv_uploaded"

ENTITY = "application"

# The prefix every CV object is stored under, and what prod's lifecycle rules
# match on (T30). A literal from here, never anything a caller sends.
CV_FOLDER = "cvs"

# How many CVs one request may carry. The number the product promises — an HR
# drops a folder of a hundred on an opening and walks away — and a ceiling, so
# a request cannot ask this instance to open ten thousand files. A batch above
# it is refused whole rather than truncated: silently screening the first
# hundred of five hundred is worse than saying no.
MAX_CV_FILES = 100

# The most one CV may weigh. Generous for a document that is mostly text, and
# small enough that a hundred of them fit inside `MAX_REQUEST_BYTES` with room
# to spare. Checked per file, where the answer can name the file — the request
# limit can only say the request was too big.
MAX_CV_BYTES = 5 * 1024 * 1024

_UNVERIFIED = "Confirm your email address before uploading CVs."
_NO_FILES = "Attach at least one CV."
_TOO_MANY_FILES = f"Send at most {MAX_CV_FILES} CVs at a time."

# Per-file refusals. These reach the HR beside the file's own name, so each one
# says what is wrong with *that* file and what to do about it.
_EMPTY_FILE = "This file is empty."
_UNSUPPORTED_FILE = "A CV must be a PDF or a Word (.docx) document."
_FILE_TOO_LARGE = f"This file is larger than the {MAX_CV_BYTES // (1024 * 1024)} MB limit."
_DUPLICATE = "This CV has already been sent to this opening."
_UNNAMED_FILE = "cv"


@dataclass(frozen=True)
class Rejected:
    """One file of the batch that was not taken, and why.

    `index` is the file's position in the request. It is what a client matches
    a refusal back to the file it picked: two files dragged from two folders can
    carry the same name, and then the name alone does not identify either.
    """

    index: int
    file_name: str
    code: str
    message: str


@dataclass(frozen=True)
class Accepted:
    """One file of the batch that became an application."""

    index: int
    application: Application


async def upload_cvs(
    db: AsyncSession,
    scope: Scope,
    store: ObjectStore,
    queue: TaskQueue,
    ip: str,
    job_id: UUID,
    *,
    files: list[IncomingFile],
    free_cv_allowance: int,
) -> tuple[list[Accepted], list[Rejected]]:
    """Take a batch of CVs for one of the caller's openings.

    Raises `ForbiddenError` for an unconfirmed address or an exhausted
    allowance, `NotFoundError` for a job that is not the caller's,
    `ConflictError` for one that is closed, and `UnprocessableError` for a
    batch that is empty or too large. Those are refusals of the **request**.

    Everything wrong with one *file* is not: a batch of a hundred CVs with one
    PNG in it is ninety-nine screenings and one line saying which file was not a
    CV, because sending the whole folder again to fix one of them is not an
    answer an HR would accept. So the per-file outcome is returned rather than
    raised, and the caller reports it.

    Files are handled **one at a time, all the way through**: read, checked,
    stored, written down. The batch may weigh fifty megabytes, most of which
    Starlette has spooled to disk, and reading them all up front to store them
    in parallel would pull every byte into this instance's memory at once. The
    cost is that a hundred CVs is a hundred sequential uploads to the bucket,
    which is seconds rather than one — worth paying against an instance that
    falls over when four HRs upload together.
    """
    if not await hr_users.has_verified_email(db, scope.hr_user_id):
        # The other half of what an unproven address must not be able to spend
        # (D4, T06.4). 403 rather than 404: the caller is who they say they are
        # and may simply not do this yet, which is something they can fix.
        raise ForbiddenError(_UNVERIFIED, code="EMAIL_NOT_VERIFIED")

    if not files:
        raise UnprocessableError(
            _NO_FILES, code="NO_FILES", errors=[{"field": "files", "message": "is empty"}]
        )
    if len(files) > MAX_CV_FILES:
        raise UnprocessableError(
            _TOO_MANY_FILES,
            code="TOO_MANY_FILES",
            errors=[{"field": "files", "message": f"must be at most {MAX_CV_FILES} files"}],
        )

    # **The ownership check.** The foreign key only says `jobs.id` exists, not
    # whose it is, so without this an application can be attached to another
    # HR's opening (T10). Through the jobs service, which answers 404 for
    # somebody else's exactly as for one that never existed.
    job = await jobs.get(scope, job_id)
    if job.status == JobStatus.CLOSED:
        # The same answer attaching a job description gets, for the same
        # reason: a closed opening is a record of what happened, not one to
        # keep sending candidates to.
        raise ConflictError("This job is closed.", code="JOB_CLOSED")

    await _check_allowance(scope, len(files), free_cv_allowance)

    accepted: list[Accepted] = []
    rejected: list[Rejected] = []
    # The hashes of this request's own files, so two copies of one CV in one
    # batch are caught before the second reaches the database.
    seen: set[str] = set()

    for index, file in enumerate(files):
        outcome = await _take_one(db, scope, store, queue, ip, job_id, index, file, seen)
        if isinstance(outcome, Rejected):
            rejected.append(outcome)
        else:
            accepted.append(outcome)

    # Counts and ids only. A CV's filename is usually the candidate's own name,
    # which is not something logs are allowed to hold.
    logger.info(
        "CVs uploaded",
        extra={
            "event": CV_UPLOADED,
            "hrUserId": str(scope.hr_user_id),
            "jobId": str(job_id),
            "accepted": len(accepted),
            "rejected": len(rejected),
        },
    )
    return accepted, rejected


async def list_page(
    scope: Scope, job_id: UUID, *, after: UUID | None, limit: int
) -> tuple[Sequence[Application], dict[UUID, str], UUID | None]:
    """A page of one opening's applications, what each was last decided to be,
    and the cursor for the next page.

    Raises `NotFoundError` for a job that is not the caller's — the same answer
    uploading to it gives, and for the same reason: a 403 would confirm the id
    is real.

    Asks the repository for one more row than the page holds. That extra row is
    never returned — it is only how the answer to "is there more?" is obtained
    without counting the whole table to find out.

    The decisions come from `cv_screenings`, through its own service, because
    **the latest screening is the one that stands** and that rule belongs to
    that feature rather than being spelled out again here. One query for the
    page and one for its decisions, whatever the page size.
    """
    # The ownership check, before any application is read. The applications
    # themselves are scoped too, so this is not what makes the read safe — it is
    # what makes an opening that is not the caller's answer 404 rather than an
    # empty page, which is a different and misleading thing to say.
    await jobs.get(scope, job_id)

    found = await repository.list_page(scope, job_id, after=after, limit=limit + 1)
    page = found[:limit]
    next_cursor = page[-1].id if len(found) > limit else None
    decisions = await cv_screenings.decisions_of(scope, [application.id for application in page])
    return page, decisions, next_cursor


async def _take_one(
    db: AsyncSession,
    scope: Scope,
    store: ObjectStore,
    queue: TaskQueue,
    ip: str,
    job_id: UUID,
    index: int,
    file: IncomingFile,
    seen: set[str],
) -> Accepted | Rejected:
    """One file: read it, check it, store it, write the row, queue the work."""
    file_name = documents.clean_file_name(file.filename) or _UNNAMED_FILE
    # Bounded by `MAX_REQUEST_BYTES`, which has already turned away a body too
    # big to hold — so this reads a file that is known to fit in memory.
    data = await file.read()

    if not data:
        return Rejected(index, file_name, "EMPTY_FILE", _EMPTY_FILE)
    if len(data) > MAX_CV_BYTES:
        return Rejected(index, file_name, "FILE_TOO_LARGE", _FILE_TOO_LARGE)

    content_type = documents.document_type(data)
    if content_type is None:
        return Rejected(index, file_name, "UNSUPPORTED_FILE_TYPE", _UNSUPPORTED_FILE)

    content_hash = documents.content_hash(data)
    if content_hash in seen or await repository.by_content_hash(scope, job_id, content_hash):
        return Rejected(index, file_name, "DUPLICATE_FILE", _DUPLICATE)

    # Stored before the row names it, as a JD is: a row pointing at an object
    # that was never written is a CV nobody can open, while an object nothing
    # points at costs a fraction of a cent until T30 sweeps it up.
    name = await store.put(folder=CV_FOLDER, data=data, content_type=content_type)

    try:
        # A savepoint, because the insert is the only thing here that can fail
        # on a race: two uploads of the same batch at the same moment both pass
        # the read above and `(job_id, cv_content_hash)` refuses the second
        # (T10.1). Without the savepoint that failure would poison the whole
        # transaction and lose the ninety-nine CVs that were fine.
        async with db.begin_nested():
            application = await repository.insert(
                scope,
                job_id=job_id,
                cv_file_name=file_name,
                cv_storage_uri=name,
                cv_content_hash=content_hash,
            )
    except IntegrityError:
        return Rejected(index, file_name, "DUPLICATE_FILE", _DUPLICATE)

    seen.add(content_hash)
    await audit_logs.record(
        db,
        action=CV_UPLOADED,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=application.id,
    )
    _queue_screening(queue, scope, application)
    return Accepted(index, application)


async def _check_allowance(scope: Scope, arriving: int, allowance: int) -> None:
    """Refuse a batch that would take the HR past the free allowance (D10).

    Counted from the rows rather than from a column, so there is one source of
    truth for how many CVs an HR has sent.

    **The whole batch is refused, not the part that fits.** Screening sixty of a
    hundred CVs and stopping is a decision the HR did not make and cannot see
    themselves making — the number left is in the message instead, so they can
    send that many.
    """
    used = await repository.count_for_caller(scope)
    if used + arriving <= allowance:
        return

    remaining = max(allowance - used, 0)
    raise ForbiddenError(
        f"That is {arriving} CVs and {remaining} of your {allowance} free ones are left.",
        code="FREE_ALLOWANCE_EXHAUSTED",
    )


def _queue_screening(queue: TaskQueue, scope: Scope, application: Application) -> None:
    """Ask the worker to screen this CV.

    Sent after the response, so a worker cannot reach the row before the
    transaction that wrote it commits — `TaskQueue` says why. The labels are
    read off the message by `FailApplicationMiddleware` without running the
    task, which is how a CV that runs out of retries still reaches the HR as
    FAILED.
    """
    queue.enqueue(
        screening.SCREENING_TASK,
        labels=application_labels(application_id=application.id, hr_user_id=scope.hr_user_id),
        application_id=str(application.id),
        hr_user_id=str(scope.hr_user_id),
    )
