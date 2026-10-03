"""The server's own line into each live interview call (D21, 2026-09-28).

One task per call, in the API process that opened it: it hears the call
through OpenAI's sideband, keeps what was said as OpenAI heard it, and
**conducts it** (2026-10-01, `conductor.py`): answers the interviewer's tool
calls with the next question, tells her when time is short, **hangs up at the
time limit** (the page's timer is only the page's), and **hangs up at once if
the page writes to her**. What it heard is what the interview is scored from.

In the API rather than on the worker: a call is a few minutes of an idle
connection, and the worker's few task slots are for CPU and model work that
should not wait behind one. A restart loses the line either way, which is
what LOST is for: the result then goes to the HR, never a pass.
"""

import asyncio
import contextlib
import logging
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.ownership import Scope
from app.core.voice import VoiceClient, VoiceError
from app.features.interviews import service
from app.features.interviews.agenda import Agenda
from app.features.interviews.conductor import Conductor
from app.features.interviews.model import HeardState
from app.features.interviews.simple_call import SimpleCall

logger = logging.getLogger(__name__)

# How far past the interview's own length a call may run before the server
# ends it whatever else is happening: the greeting and goodbye, and a slow
# network, not a second interview.
OVERRUN_SECONDS = 60
# How often the call's clock is looked at.
TICK_SECONDS = 1.0
# After hanging up, how long the last transcripts may take to arrive: the
# candidate's final words are transcribed after they are spoken.
DRAIN_SECONDS = 3.0

# Put on the queue when the line closes, or could not be opened.
_CLOSED = object()
_LOST = object()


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
        """Hear and conduct `call` to its end, and store what was heard: by
        herself on a simple call, the server deciding every turn on a guided
        one (`INTERVIEW_STYLE`)."""
        conductor: Conductor | SimpleCall = (
            SimpleCall(questions=call.questions, max_seconds=call.max_seconds)
            if call.simple
            else Conductor(
                agenda=Agenda(
                    opening=call.opening,
                    questions=call.questions,
                    closing=call.closing,
                    technical=call.technical,
                    notes=call.notes,
                ),
                max_seconds=call.max_seconds,
                greeting=call.greeting,
            )
        )
        events: asyncio.Queue[Any] = asyncio.Queue()
        reader = asyncio.create_task(self._read(call.call_id, events))
        loop = asyncio.get_running_loop()
        began = loop.time()
        state = HeardState.HEARD
        try:
            while True:
                try:
                    event = await asyncio.wait_for(events.get(), TICK_SECONDS)
                except TimeoutError:
                    event = None
                at = loop.time() - began
                if event is _CLOSED:
                    break
                if event is _LOST:
                    # Nothing heard that can be trusted. The call still has
                    # to end on time, since the page's timer is the only other
                    # thing holding it.
                    state = HeardState.LOST
                    self._end_later(call, call.max_seconds + OVERRUN_SECONDS - at)
                    break
                if event is not None and event.get("type") == "error":
                    # Said only to this line: something the server sent was
                    # refused. Logged, so a refused reply is seen.
                    logger.warning(
                        "the call refused something the server sent",
                        extra={
                            "event": "interview.line_refused",
                            "interviewId": str(call.interview_id),
                            "code": (event.get("error") or {}).get("code"),
                            "detail": (event.get("error") or {}).get("message"),
                        },
                    )
                sends = conductor.tick(at) if event is None else conductor.take(event, at)
                for sent in sends:
                    await self._send(call.call_id, sent)
                if conductor.tampered:
                    state = HeardState.TAMPERED
                    logger.warning(
                        "the page wrote to the interviewer, so the call was ended",
                        extra={
                            "event": "interview.tampered",
                            "interviewId": str(call.interview_id),
                        },
                    )
                    await self._hang_up(call.call_id)
                    break
                due = conductor.hang_up_at
                if (due is not None and at >= due) or at >= call.max_seconds + OVERRUN_SECONDS:
                    # Over: cut, and what was said up to here stands.
                    await self._hang_up(call.call_id)
                    await self._drain(conductor, events)
                    break
        except asyncio.CancelledError:
            reader.cancel()
            await asyncio.shield(self._store(call, conductor, HeardState.LOST))
            raise
        reader.cancel()
        await self._store(call, conductor, state)

    @staticmethod
    async def _drain(conductor: Conductor | SimpleCall, events: asyncio.Queue[Any]) -> None:
        """Hear what is still arriving after the hang-up, nothing sent back."""
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(DRAIN_SECONDS):
                while (event := await events.get()) not in (_CLOSED, _LOST):
                    conductor.hearing.take(event)

    async def _read(self, call_id: str, events: asyncio.Queue[Any]) -> None:
        try:
            async for event in self._voice.listen(call_id):
                await events.put(event)
        except VoiceError:
            await events.put(_LOST)
            return
        await events.put(_CLOSED)

    async def _send(self, call_id: str, event: dict[str, Any]) -> None:
        try:
            await self._voice.send(call_id, event)
        except VoiceError:
            logger.warning(
                "could not talk to the interviewer on the call's line",
                extra={"event": "interview.line_send_failed", "kind": event.get("type")},
            )

    def _end_later(self, call: service.OpenedInterviewCall, seconds: float) -> None:
        async def later() -> None:
            await asyncio.sleep(max(seconds, 0))
            await self._hang_up(call.call_id)

        line = asyncio.create_task(later(), name=f"call-end:{call.call_id}")
        self._lines.add(line)
        line.add_done_callback(self._lines.discard)

    async def _hang_up(self, call_id: str) -> None:
        with contextlib.suppress(VoiceError):
            await self._voice.hang_up(call_id)

    async def _store(
        self,
        call: service.OpenedInterviewCall,
        conductor: Conductor | SimpleCall,
        state: HeardState,
    ) -> None:
        try:
            async with self._session_factory() as db:
                await service.store_hearing(
                    db,
                    Scope(db, call.hr_user_id),
                    call.interview_id,
                    call.call_id,
                    heard=conductor.hearing.heard(),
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
