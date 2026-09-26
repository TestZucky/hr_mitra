"""The interview's work on the worker (D21): sending a link, and scoring a
completed call. Glue, like every task here: a session of its own and the
service call that holds the rules."""

from collections.abc import Awaitable, Callable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.llm import LlmClient
from app.core.mailer import Mailer
from app.core.ownership import Scope
from app.core.storage import ObjectStore
from app.core.voice import VoiceClient
from app.features.interviews import service


def invite_task(
    session_factory: async_sessionmaker[AsyncSession], mailer: Mailer, settings: Settings
) -> Callable[[str, str], Awaitable[None]]:
    """Send the link to a candidate the HR — or a lowered bar — just moved into
    the telephonic round. Does nothing for one already sent a link."""

    async def invite(application_id: str, hr_user_id: str) -> None:
        async with session_factory() as session:
            scope = Scope(session, UUID(hr_user_id))
            await service.invite_if_due(session, scope, mailer, settings, UUID(application_id))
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
            await service.score(
                session, scope, store, voice, llm, mailer, settings, UUID(interview_id)
            )
            await session.commit()

    return score
