"""The server's own line into each live interview call (D21, 2026-09-28).

One task per call, in the API process that opened it: it hears the call
through OpenAI's sideband, keeps what the candidate said as OpenAI heard it,
**hangs up at the time limit** (the page's timer is only the page's), and
**hangs up at once if the page rewrites the session**. What it heard is what
the interview is scored from.

In the API rather than on the worker: a call is a few minutes of an idle
connection, and the worker's few task slots are for CPU and model work that
should not wait behind one. A restart loses the line either way, which is
what LOST is for: the result then goes to the HR, never a pass.
"""

import asyncio
import contextlib
import logging
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.ownership import Scope
from app.core.voice import VoiceClient, VoiceError
from app.features.interviews import service
from app.features.interviews.hearing import Hearing
from app.features.interviews.model import HeardState

logger = logging.getLogger(__name__)

# How far past the interview's own length a call may run before the server
# ends it: the greeting and goodbye, and a slow network, not a second interview.
OVERRUN_SECONDS = 60


class CallListeners:
    """Every line this process has open, so shutdown can close them and say so."""

    def __init__(
        self, voice: VoiceClient, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        self._voice = voice
        self._session_factory = session_factory
        self._lines: set[asyncio.Task[None]] = set()

    async def listen(self, call: service.OpenedInterviewCall) -> None:
        """Start hearing `call` and return at once. Handed to `after_commit`,
        so the row naming the call is committed before anything is stored."""
        line = asyncio.create_task(self.hear(call), name=f"call-line:{call.call_id}")
        self._lines.add(line)
        line.add_done_callback(self._lines.discard)

    async def close(self) -> None:
        """At shutdown: every line still open is cut, and stored as LOST."""
        for line in list(self._lines):
            line.cancel()
        await asyncio.gather(*self._lines, return_exceptions=True)

    async def hear(self, call: service.OpenedInterviewCall) -> None:
        """Hear `call` to its end, and store what was heard."""
        hearing = Hearing(questions=call.questions)
        state = HeardState.HEARD
        try:
            async with asyncio.timeout(call.max_seconds + OVERRUN_SECONDS):
                async for event in self._voice.listen(call.call_id):
                    hearing.take(event)
                    if hearing.tampered:
                        state = HeardState.TAMPERED
                        logger.warning(
                            "the page changed an interview's session, so the call was ended",
                            extra={
                                "event": "interview.tampered",
                                "interviewId": str(call.interview_id),
                            },
                        )
                        await self._hang_up(call.call_id)
                        break
        except TimeoutError:
            # Over time: cut, and what was said up to here stands.
            await self._hang_up(call.call_id)
        except VoiceError:
            # Nothing heard that can be trusted. The call still has to end on
            # time, since the page's timer is the only other thing holding it.
            state = HeardState.LOST
            self._end_later(call)
        except asyncio.CancelledError:
            await asyncio.shield(self._store(call, hearing, HeardState.LOST))
            raise
        await self._store(call, hearing, state)

    def _end_later(self, call: service.OpenedInterviewCall) -> None:
        async def later() -> None:
            await asyncio.sleep(call.max_seconds + OVERRUN_SECONDS)
            await self._hang_up(call.call_id)

        line = asyncio.create_task(later(), name=f"call-end:{call.call_id}")
        self._lines.add(line)
        line.add_done_callback(self._lines.discard)

    async def _hang_up(self, call_id: str) -> None:
        with contextlib.suppress(VoiceError):
            await self._voice.hang_up(call_id)

    async def _store(
        self, call: service.OpenedInterviewCall, hearing: Hearing, state: HeardState
    ) -> None:
        try:
            async with self._session_factory() as db:
                await service.store_hearing(
                    db,
                    Scope(db, call.hr_user_id),
                    call.interview_id,
                    call.call_id,
                    heard=hearing.heard(),
                    state=state,
                )
                await db.commit()
        except Exception:
            # Left LISTENING, which the scoring treats like LOST once the call
            # is long over: to the HR, never a pass.
            logger.exception(
                "what an interview call heard could not be stored",
                extra={
                    "event": "interview.hearing_not_stored",
                    "interviewId": str(call.interview_id),
                },
            )


def call_listeners(request: Request) -> CallListeners:
    """The process's one set of lines, made at startup."""
    listeners: CallListeners = request.app.state.call_listeners
    return listeners


Listeners = Annotated[CallListeners, Depends(call_listeners)]
