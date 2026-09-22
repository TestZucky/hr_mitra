"""What happens to an application when the task working on it runs out of retries.

taskiq's answer to a task that has exhausted its retries is a line in the log,
which is no answer at all for an HR watching a CV that never finishes. T11's
rule is that a job which keeps failing ends in a visible failed state, never
silently dropped — so this middleware turns the last failure into
`status = FAILED` and a reason on the row the HR is looking at.

The task carries the two labels this needs. `hr_user_id` is one of them on
purpose: the write goes through a `Scope` like every other owned write, so a
task cannot be crafted to mark another HR's application failed.
"""

import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from taskiq import TaskiqMessage, TaskiqMiddleware, TaskiqResult

from app.core.ownership import Scope
from app.core.queue import MAX_ATTEMPTS
from app.features.applications import repository as applications

logger = logging.getLogger(__name__)

APPLICATION_ID_LABEL = "application_id"
HR_USER_ID_LABEL = "hr_user_id"

# What the HR is shown. Deliberately about them and not about us: they cannot
# act on a stack trace, and the one thing they can do is send the file again.
EXHAUSTED_REASON = "We could not read this CV after several attempts. Try uploading it again."


def application_labels(*, application_id: UUID, hr_user_id: UUID) -> dict[str, str]:
    """The labels every task about an application is sent with.

    Strings, because labels travel through Redis as part of the message and
    come back as strings whatever they went in as.
    """
    return {
        APPLICATION_ID_LABEL: str(application_id),
        HR_USER_ID_LABEL: str(hr_user_id),
    }


class FailApplicationMiddleware(TaskiqMiddleware):
    """Marks an application FAILED once its task has no retries left.

    Holds a session factory rather than a session: `on_error` is called on the
    worker's own timeline, not inside a request, so there is no unit of work to
    join and this opens and commits one of its own.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        super().__init__()
        self._session_factory = session_factory

    async def on_error(
        self,
        message: TaskiqMessage,
        result: TaskiqResult[object],
        exception: BaseException,
    ) -> None:
        """Called for every failed attempt, so most of the time this does nothing.

        The arithmetic matches `SmartRetryMiddleware`'s exactly — it counts the
        attempt that just failed and compares against the same label — because
        the two must agree on which failure was the last one. Read from the
        message rather than shared with that middleware, so the order they are
        registered in cannot change the answer.
        """
        identifiers = _identifiers(message)
        if identifiers is None:
            return

        attempts = int(message.labels.get("_retries", 0)) + 1
        allowed = int(message.labels.get("max_retries", MAX_ATTEMPTS))
        if attempts < allowed:
            return

        application_id, hr_user_id = identifiers
        async with self._session_factory() as session:
            scope = Scope(session, hr_user_id)
            failed = await applications.mark_failed(scope, application_id, EXHAUSTED_REASON)
            await session.commit()

        logger.warning(
            "application screening gave up",
            extra={
                "event": "application.failed",
                "applicationId": str(application_id),
                "queueTask": message.task_name,
                "attempts": attempts,
                "found": failed is not None,
                "cause": type(exception).__name__,
            },
        )


def _identifiers(message: TaskiqMessage) -> tuple[UUID, UUID] | None:
    """The application and its owner, or `None` for a task about neither.

    A malformed label is worth a line in the log and nothing else: it cannot be
    fixed by retrying and it is not the failure the HR is waiting on.
    """
    raw_application = message.labels.get(APPLICATION_ID_LABEL)
    raw_hr_user = message.labels.get(HR_USER_ID_LABEL)
    if raw_application is None or raw_hr_user is None:
        return None

    try:
        return UUID(str(raw_application)), UUID(str(raw_hr_user))
    except ValueError:
        logger.warning(
            "task carried an unreadable application label",
            extra={"event": "task.bad_label", "queueTask": message.task_name},
        )
        return None
