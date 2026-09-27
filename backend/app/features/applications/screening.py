"""What the worker is asked to do about one uploaded CV.

The task's name and the labels it carries, and nothing else yet, T15 writes the
extraction it starts with and T17 the decision it ends in.

Here rather than in `tasks.py` for the reason `jobs/requirements.py` holds
`EXTRACTION_TASK`: the service queues the work and the worker registers it, and
the module that *runs* the task has to import the service to do so. A name kept
there would make the two import each other.
"""

from uuid import UUID

# What the worker's side of this is called on the queue. Enqueued by T14.1 and
# registered by T17, **until then no worker answers to it**, so an uploaded CV
# stays UPLOADED and the worker logs that the task is not registered.
SCREENING_TASK = "screen_application"

# The sweep that puts a CV back on the queue when the message about it never
# got there (`tasks.requeue_stranded_task`), fired by `app/scheduler.py`.
REQUEUE_TASK = "applications.requeue_stranded"

APPLICATION_ID_LABEL = "application_id"
HR_USER_ID_LABEL = "hr_user_id"


def application_labels(*, application_id: UUID, hr_user_id: UUID) -> dict[str, str]:
    """The labels every task about an application is sent with.

    Labels rather than only arguments, because `FailApplicationMiddleware`
    reads them off the message *without running the task*, that is how a CV
    whose retries are gone still reaches the HR as FAILED. `hr_user_id` is one
    of them on purpose: the write goes through a `Scope` like every other owned
    write, so a task cannot be crafted to fail another HR's application.

    Strings, because labels travel through Redis as part of the message and
    come back as strings whatever they went in as.
    """
    return {
        APPLICATION_ID_LABEL: str(application_id),
        HR_USER_ID_LABEL: str(hr_user_id),
    }
