"""Writing the history as the queue works (T42.1, D20).

One middleware, registered on two brokers: the API's, where a task is *sent*,
and the worker's, where it *runs*. The scheduler records nothing — it only
re-sends retries the worker has already recorded, and kicks the purge, whose
row starts when a worker picks it up.

**Recording never breaks the task.** Every write is its own short transaction,
and one that fails is logged and counted and then forgotten: a CV must not go
unscreened because the history of screening it could not be written.
"""

import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from taskiq import TaskiqMessage, TaskiqMiddleware, TaskiqResult
from taskiq.exceptions import NoResultError

from app.core.metrics import record_task_run_failure
from app.core.queue import MAX_ATTEMPTS
from app.features.task_runs import repository

logger = logging.getLogger(__name__)

# The arguments a task is about, by the names the features send them under.
# One of the first two, or neither for the purge.
_SUBJECT_ARGUMENTS = ("application_id", "job_id")
_OWNER_ARGUMENT = "hr_user_id"


class TaskRunMiddleware(TaskiqMiddleware):
    """Records each task in `task_runs` as it is sent, runs, retries and ends.

    Takes a function that returns the session factory rather than the factory
    itself, because the API's is swapped after the app is built — by the tests,
    which bind it to a transaction they roll back.
    """

    def __init__(self, sessions: Callable[[], async_sessionmaker[AsyncSession]]) -> None:
        super().__init__()
        self._sessions = sessions

    async def pre_send(self, message: TaskiqMessage) -> TaskiqMessage:
        subject_id, hr_user_id = _about(message)
        await self._record(
            "sent",
            message,
            lambda db: repository.record_sent(
                db,
                task_id=message.task_id,
                task_name=message.task_name,
                subject_id=subject_id,
                hr_user_id=hr_user_id,
            ),
        )
        return message

    async def pre_execute(self, message: TaskiqMessage) -> TaskiqMessage:
        subject_id, hr_user_id = _about(message)
        await self._record(
            "started",
            message,
            lambda db: repository.record_started(
                db,
                task_id=message.task_id,
                task_name=message.task_name,
                subject_id=subject_id,
                hr_user_id=hr_user_id,
                attempt=_attempt(message),
            ),
        )
        return message

    async def on_error(
        self, message: TaskiqMessage, result: TaskiqResult[object], exception: BaseException
    ) -> None:
        """RETRYING while attempts remain, FAILED on the last — judged against
        the attempt the row recorded at the start (see `record_failure`).

        The retry middleware lets these two through without retrying, so they
        are allowed one attempt.
        """
        retried = (
            not isinstance(exception, NoResultError)
            and str(message.labels.get("retry_on_error", "true")).lower() != "false"
        )
        allowed = int(message.labels.get("max_retries", MAX_ATTEMPTS)) if retried else 1
        await self._record(
            "failed",
            message,
            lambda db: repository.record_failure(
                db,
                task_id=message.task_id,
                attempts_allowed=allowed,
                duration_ms=_milliseconds(result),
                error_type=type(exception).__name__,
            ),
        )

    async def post_execute(self, message: TaskiqMessage, result: TaskiqResult[object]) -> None:
        """Only success: a failure has been recorded by `on_error`, which runs first."""
        if result.is_err:
            return
        await self._record(
            "succeeded",
            message,
            lambda db: repository.record_success(
                db, task_id=message.task_id, duration_ms=_milliseconds(result)
            ),
        )

    async def _record(
        self,
        stage: str,
        message: TaskiqMessage,
        write: Callable[[AsyncSession], Awaitable[None]],
    ) -> None:
        """One write in its own transaction. **Broad on purpose**: whatever
        went wrong — a database away, a constraint, a bug here — the task goes
        on, and the line and the counter below are what say the history has a
        hole."""
        try:
            async with self._sessions()() as db:
                await write(db)
                await db.commit()
        except Exception:
            record_task_run_failure(stage)
            logger.warning(
                "could not record a task",
                exc_info=True,
                extra={
                    "event": "task_run.record_failed",
                    "queueTask": message.task_name,
                    "stage": stage,
                },
            )


def _attempt(message: TaskiqMessage) -> int:
    """Which attempt this is, counting from one — `_retries` is how many came before."""
    return int(message.labels.get("_retries", 0)) + 1


def _milliseconds(result: TaskiqResult[object]) -> int:
    return round(result.execution_time * 1000)


def _about(message: TaskiqMessage) -> tuple[UUID | None, UUID | None]:
    """The id the task is about and its owner, from its arguments. `None` for
    what is absent or not an id — a history row is not worth failing over."""
    subject = next(
        (message.kwargs[name] for name in _SUBJECT_ARGUMENTS if name in message.kwargs), None
    )
    return _uuid(subject), _uuid(message.kwargs.get(_OWNER_ARGUMENT))


def _uuid(value: object) -> UUID | None:
    try:
        return UUID(str(value)) if value is not None else None
    except ValueError:
        return None
