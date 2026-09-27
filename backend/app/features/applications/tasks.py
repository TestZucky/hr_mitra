"""Screening one CV on the worker, and what happens when it runs out of retries.

taskiq's answer to a task that has exhausted its retries is a line in the log,
which is no answer at all for an HR watching a CV that never finishes. T11's
rule is that a job which keeps failing ends in a visible failed state, never
silently dropped, so this middleware turns the last failure into
`status = FAILED` and a reason on the row the HR is looking at.

The task carries the two labels the middleware needs, which `screening.py`
writes and this module reads back.

**The task is built with its collaborators rather than reaching for them**, the
same shape `jobs/tasks.py` has: there is no request here to hang a session, an
object store or a model client off, and a module-level one would be built at
import time by whatever imported this, including the API, which never runs it.
`app/worker.py` calls the factory below once, with the things that process owns.
"""

import logging
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from taskiq import AsyncBroker, TaskiqMessage, TaskiqMiddleware, TaskiqResult
from taskiq.kicker import AsyncKicker

from app.core.llm import LlmClient
from app.core.ownership import Scope
from app.core.queue import depth as queue_depth
from app.core.queue import out_of_attempts, trace_labels
from app.core.storage import ObjectStore
from app.features.applications import repository as applications
from app.features.applications import service
from app.features.applications.screening import (
    APPLICATION_ID_LABEL,
    HR_USER_ID_LABEL,
    SCREENING_TASK,
    application_labels,
)

logger = logging.getLogger(__name__)

# What the HR is shown. Deliberately about them and not about us: they cannot
# act on a stack trace, and the one thing they can do is send the file again.
EXHAUSTED_REASON = "We could not read this CV after several attempts. Try uploading it again."


# What happens once a CV has been screened, in its own transaction, sending a
# passing candidate their interview link (D21). Handed in by the worker rather
# than imported, because the feature that does it imports this one.
AfterScreening = Callable[[AsyncSession, Scope, UUID], Awaitable[object]]


def screen_application_task(
    session_factory: async_sessionmaker[AsyncSession],
    store: ObjectStore,
    llm: LlmClient,
    after_screening: AfterScreening | None = None,
) -> Callable[[str, str], Awaitable[None]]:
    """Build the task that takes one uploaded CV all the way to a decision.

    Two steps, in order: read the text out of the file (T15.2), then read the
    candidate and decide them against the opening in one model call,
    placing a CV uploaded without an opening in the one it fits best on the
    way (T16.1, T35.1, T17.3). **This is the task `POST /jobs/{id}/applications`
    has been enqueuing since T14.1.**

    **Each step commits.** Not one transaction: the claim has to be visible.
    `PROCESSING` is what tells the HR's screen a CV is being worked on, and
    what a dead worker leaves behind for another to pick up (T11.2a), neither
    happens if it is only ever committed at the very end.

    The arguments arrive as strings: they travel through Redis as JSON, so a
    UUID goes in as text and comes back as text whatever it was sent as.
    """

    async def screen_application(application_id: str, hr_user_id: str) -> None:
        owner = UUID(hr_user_id)
        application = UUID(application_id)

        # Written out rather than looped, because the two are not
        # interchangeable: the second reads what the first wrote, and returns
        # without writing anything when it finds nothing left to do. That is
        # what makes a CV already decided as unreadable skip the model call.
        async with session_factory() as session:
            await service.extract_cv_text(session, Scope(session, owner), store, application)
            await session.commit()

        async with session_factory() as session:
            await service.screen_cv(session, Scope(session, owner), llm, application)
            await session.commit()

        # After the screening has committed, so a link is only ever sent about
        # a decision that stands, and in a transaction of its own, so an email
        # that fails cannot take the screening with it.
        #
        # **A failure here retries this whole task, and that is the invite's
        # retry.** The two steps above find the row already decided and return
        # without a model call, so a second attempt only asks for the link
        # again, and `invite_if_due` sends at most one. Should the attempts run
        # out, `mark_failed` leaves a decided row alone, so the screening
        # stands either way.
        if after_screening is not None:
            async with session_factory() as session:
                await after_screening(session, Scope(session, owner), application)
                await session.commit()

    return screen_application


def requeue_stranded_task(
    session_factory: async_sessionmaker[AsyncSession], broker: AsyncBroker, redis: Redis
) -> Callable[[], Awaitable[None]]:
    """Build the sweep that sends a CV whose screening was never queued.

    **Only while the queue is empty.** A CV at UPLOADED behind a busy or
    stopped worker still has its message coming, and sending a second one
    could let two workers screen it at once, two model calls. With nothing
    waiting, nothing scheduled and nothing held but this sweep's own message,
    no message about any CV exists, so every old UPLOADED row is one whose
    message was lost, and the screening's own claim makes sending it safe.
    A busy queue is left for a later sweep.
    """

    async def requeue_stranded() -> None:
        now = await queue_depth(redis)
        if now.waiting != 0 or now.scheduled_retries != 0 or now.held > 1:
            return

        async with session_factory() as session:
            stranded = await service.stranded_uploads(session)
        for application_id, hr_user_id in stranded:
            # What `service._queue_screening` sends, so the task and its
            # failure middleware cannot tell the two apart.
            labels = application_labels(application_id=application_id, hr_user_id=hr_user_id)
            kicker: AsyncKicker[Any, Any] = AsyncKicker(
                SCREENING_TASK, broker, {**labels, **trace_labels()}
            )
            await kicker.kiq(application_id=str(application_id), hr_user_id=str(hr_user_id))
        if stranded:
            logger.warning(
                "sent CVs whose screening was never queued",
                extra={"event": "application.requeued", "applications": len(stranded)},
            )

    return requeue_stranded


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

        Which failure is the last one is `out_of_attempts`, read from the
        message rather than shared with the retry middleware, so the order they
        are registered in cannot change the answer.
        """
        identifiers = _identifiers(message)
        if identifiers is None or not out_of_attempts(message):
            return
        attempts = int(message.labels.get("_retries", 0)) + 1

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
                # False for a row that is gone, and for one already decided,
                # where what gave up was the interview link after it.
                "markedFailed": failed is not None,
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
