"""Every query and write against `applications`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a worker cannot be handed a task that reaches into another
HR's candidates.
"""

from collections.abc import Sequence
from uuid import UUID

from app.core.ownership import Scope
from app.features.applications.model import Application, ApplicationStatus

# The statuses a queued task may pick up. UPLOADED is the ordinary case;
# PROCESSING is a task that was already claimed and whose worker then died,
# which the stream redelivers and which must be allowed to run again.
CLAIMABLE = (ApplicationStatus.UPLOADED, ApplicationStatus.PROCESSING)


async def get_by_id(scope: Scope, application_id: UUID) -> Application | None:
    """`None` for another HR's application, exactly as for one that was never
    created."""
    return await scope.first(Application, Application.id == application_id)


async def claim_for_processing(scope: Scope, application_id: UUID) -> Application | None:
    """Take this application for screening, or `None` if there is nothing to do.

    **This is the idempotency key.** A Redis stream redelivers a message whose
    worker died before acknowledging it, so a task must expect to run twice —
    and screening a CV twice means paying for a second model call and writing a
    second decision nobody asked for.

    Rather than a lock in Redis, which can be lost exactly when the worker
    holding it dies, the claim is the row's own status. An application that has
    already been SCREENED, or that the HR has since SHORTLISTED or REJECTED, is
    not claimable and the redelivered task returns having changed nothing.

    PROCESSING *is* claimable, deliberately: it is what a dead worker leaves
    behind, and refusing it would strand the CV in a status it never leaves.
    """
    application = await get_by_id(scope, application_id)
    if application is None or application.status not in CLAIMABLE:
        return None

    application.status = ApplicationStatus.PROCESSING
    # Cleared on a fresh attempt, so a reason left by a previous failure cannot
    # be read as describing this one.
    application.failure_reason = None
    return application


async def mark_failed(scope: Scope, application_id: UUID, reason: str) -> Application | None:
    """Give up on this application, with something the HR can read.

    Returns `None` when there is no such application of the caller's — a task
    can outlive the row it was about, and a failure to record a failure is not
    worth raising over.
    """
    application = await get_by_id(scope, application_id)
    if application is None:
        return None

    application.status = ApplicationStatus.FAILED
    application.failure_reason = reason
    return application


async def by_content_hash(scope: Scope, job_id: UUID, content_hash: str) -> Application | None:
    """The application this job already has for these exact bytes, if any.

    What T14.1 reports a duplicate from. The unique constraint on
    `(job_id, cv_content_hash)` is what actually enforces it — this read is how
    the upload answers "you already sent this one" instead of letting the
    insert fail. Scoped like everything else, so it cannot be used to ask
    whether another HR has seen a file.
    """
    return await scope.first(
        Application, Application.job_id == job_id, Application.cv_content_hash == content_hash
    )


async def list_page(
    scope: Scope, job_id: UUID, *, after: UUID | None, limit: int
) -> Sequence[Application]:
    """One page of this opening's applications, newest first.

    Keyset, not offset, for the reason `jobs` is: `id` is a uuid7, so it
    already sorts by the moment the row was made, and paging on it means a CV
    uploaded while somebody is reading cannot shunt the next page and make them
    see a row twice — or miss one. That matters more here than on jobs, because
    this is the list a screen **polls** while a batch is being uploaded.

    Returns up to `limit` rows; the caller asks for one more than it needs to
    find out whether another page exists.
    """
    criteria = [Application.job_id == job_id]
    if after is not None:
        criteria.append(Application.id < after)

    return await scope.all(Application, *criteria, order_by=Application.id.desc(), limit=limit)


async def count_for_caller(scope: Scope) -> int:
    """How many CVs this HR has uploaded, across every opening.

    The free allowance is counted rather than stored (D10): a column would be a
    second source of truth for a number these rows already answer, and it would
    have to be kept in step with every insert and every deletion.
    """
    return await scope.count(Application)


async def insert(
    scope: Scope,
    *,
    job_id: UUID,
    cv_file_name: str,
    cv_storage_uri: str,
    cv_content_hash: str,
) -> Application:
    """One uploaded CV, before the worker has looked at it.

    `status` is left to the column's own default of UPLOADED — the row is a
    file and nothing more until a task claims it.
    """
    return await scope.insert(
        Application(
            job_id=job_id,
            cv_file_name=cv_file_name,
            cv_storage_uri=cv_storage_uri,
            cv_content_hash=cv_content_hash,
        )
    )
