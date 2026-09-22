"""Every query and write against `applications`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a worker cannot be handed a task that reaches into another
HR's candidates.
"""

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
