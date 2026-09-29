"""The interview's work on the worker (D21): sending a link, scoring a
completed call, and completing a whole call whose recording never came. Glue,
like every task here: a session of its own and the service call that holds the
rules."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from taskiq import AsyncBroker, TaskiqMessage, TaskiqMiddleware, TaskiqResult
from taskiq.kicker import AsyncKicker

from app.core.config import Settings
from app.core.llm import LlmClient
from app.core.mailer import Mailer
from app.core.ownership import Scope
from app.core.queue import out_of_attempts, trace_labels
from app.core.storage import ObjectStore
from app.core.voice import VoiceClient
from app.features.interviews import service
from app.features.interviews.names import INTERVIEW_LABEL, SCORE_TASK

logger = logging.getLogger(__name__)


def invite_task(
    session_factory: async_sessionmaker[AsyncSession],
    mailer: Mailer,
    llm: LlmClient,
    settings: Settings,
) -> Callable[[str, str], Awaitable[None]]:
    """Send the link to a candidate the HR, or a lowered bar, just moved into
    the telephonic round. Does nothing for one already sent a link."""

    async def invite(application_id: str, hr_user_id: str) -> None:
        async with session_factory() as session:
            scope = Scope(session, UUID(hr_user_id))
            await service.invite_if_due(session, scope, mailer, llm, settings, UUID(application_id))
            await session.commit()

    return invite


def score_task(
    session_factory: async_sessionmaker[AsyncSession],
    store: ObjectStore,
    voice: VoiceClient,
    llm: LlmClient,
    mailer: Mailer,
    settings: Settings,
) -> Callable[[str, str], Awaitable[None]]:
    """Transcribe, mark and decide a completed interview."""

    async def score(interview_id: str, hr_user_id: str) -> None:
        async with session_factory() as session:
            scope = Scope(session, UUID(hr_user_id))
            finished_with = await service.score(
                session, scope, store, voice, llm, mailer, settings, UUID(interview_id)
            )
            await session.commit()

        # **After the commit**, so a failure before it leaves the file the
        # next attempt reads. A delete that fails here is only logged: the row
        # already forgets the file, and raising would retry a score that is
        # written.
        if finished_with is not None:
            try:
                await store.delete(name=finished_with)
            except Exception:
                logger.exception(
                    "a scored interview's candidate recording could not be deleted",
                    extra={"event": "interview.recording_left", "interviewId": interview_id},
                )

    return score


def complete_unsent_task(
    session_factory: async_sessionmaker[AsyncSession], broker: AsyncBroker, settings: Settings
) -> Callable[[], Awaitable[None]]:
    """Build the sweep that completes a whole call whose recording never
    arrived, and sends it to be scored. Each in its own transaction, committed
    before its score is queued, so the score finds it COMPLETED."""

    async def complete_unsent() -> None:
        async with session_factory() as session:
            candidates = await service.heard_not_sent(session)
        for interview_id, hr_user_id in candidates:
            async with session_factory() as session:
                completed = await service.complete_unsent(
                    session, Scope(session, hr_user_id), settings, interview_id
                )
                await session.commit()
            if not completed:
                continue
            # What `finish_interview` sends, so the score and its middleware
            # cannot tell the two apart.
            kicker: AsyncKicker[Any, Any] = AsyncKicker(
                SCORE_TASK, broker, {INTERVIEW_LABEL: str(interview_id), **trace_labels()}
            )
            await kicker.kiq(interview_id=str(interview_id), hr_user_id=str(hr_user_id))

    return complete_unsent


def give_back_expired_task(
    session_factory: async_sessionmaker[AsyncSession],
) -> Callable[[], Awaitable[None]]:
    """Build the sweep that gives back the AI phone screen of every link that
    ran out with no call started on it (2026-09-29)."""

    async def give_back_expired() -> None:
        async with session_factory() as session:
            given = await service.give_back_expired(session)
            await session.commit()
        if given:
            logger.info(
                "expired interview links gave their AI phone screens back",
                extra={"event": "interview.calls_given_back", "links": given},
            )

    return give_back_expired


class UnscoredInterviewMiddleware(TaskiqMiddleware):
    """Hands an interview to the HR once its score task has no retries left.

    The counterpart of `FailApplicationMiddleware` for the score: without it a
    call the model could not mark stays COMPLETED with no result, and the HR
    cannot decide about the candidate until it has one (`awaiting_result`).
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        mailer: Mailer,
        settings: Settings,
    ) -> None:
        super().__init__()
        self._session_factory = session_factory
        self._mailer = mailer
        self._settings = settings

    async def on_error(
        self,
        message: TaskiqMessage,
        result: TaskiqResult[object],
        exception: BaseException,
    ) -> None:
        """Called for every failed attempt of every task; acts on the last one
        of a score."""
        if message.task_name != SCORE_TASK or not out_of_attempts(message):
            return
        try:
            interview_id = UUID(str(message.labels[INTERVIEW_LABEL]))
            hr_user_id = UUID(str(message.kwargs["hr_user_id"]))
        except (KeyError, ValueError):
            logger.warning(
                "a score task carried no readable interview",
                extra={"event": "task.bad_label", "queueTask": message.task_name},
            )
            return

        async with self._session_factory() as session:
            await service.give_up_scoring(
                session, Scope(session, hr_user_id), self._mailer, self._settings, interview_id
            )
            await session.commit()
