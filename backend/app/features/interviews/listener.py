"""The server's own line into each live interview call (D21, 2026-09-28).

One task per call, in the API process that opened it: it hears the call
through OpenAI's sideband, keeps what was said as OpenAI heard it, and steps
in where it must (`live_call.py`): the greeting, a question she missed, the
time, and **the end of the session**, after her goodbye or at the time limit
(the page's timer is only the page's). What it heard is what the interview
is scored from.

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
from app.features.interviews.live_call import LiveCall
from app.features.interviews.model import HeardState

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
        """Hear `call` to its end, step in where it must, and store what was
        heard. Stored as soon as the call is to end, too, so why it ended is
        known before the page's upload arrives (a candidate who asked to talk
        later keeps the link)."""
        live = LiveCall(questions=call.questions, max_seconds=call.max_seconds)
        events: asyncio.Queue[Any] = asyncio.Queue()
        reader = asyncio.create_task(self._read(call.call_id, events))
        loop = asyncio.get_running_loop()
        began = loop.time()
        state = HeardState.HEARD
        stored_ending = False
        ticked = 0.0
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
                    # refused. Logged, so a refused command is seen.
                    logger.warning(
                        "the call refused something the server sent",
                        extra={
                            "event": "interview.line_refused",
                            "interviewId": str(call.interview_id),
                            "code": (event.get("error") or {}).get("code"),
                            "detail": (event.get("error") or {}).get("message"),
                        },
                    )
                if event is not None and event.get("type") == "session.delegation.created":
                    # She tried to look something up; `live_call` answers it.
                    # Logged, so how often candidates ask what she cannot
                    # answer is seen.
                    logger.info(
                        "the interviewer handed a question to the server",
                        extra={
                            "event": "interview.delegated",
                            "interviewId": str(call.interview_id),
                            "atSeconds": round(at, 1),
                        },
                    )
                sends = [] if event is None else live.take(event, at)
                # The clock, every second whatever arrives: a live call never
                # goes a second without an event (2026-10-03, her goodbye was
                # never seen to end, so the call was never ended).
                if event is None or at - ticked >= TICK_SECONDS:
                    ticked = at
                    sends += live.tick(at)
                for sent in sends:
                    await self._send(call.call_id, sent)
                if live.ended is not None and not stored_ending:
                    stored_ending = True
                    await self._store(call, live, HeardState.HEARD)
                due = live.hang_up_at
                if (due is not None and at >= due) or at >= call.max_seconds + OVERRUN_SECONDS:
                    # Over: closed, and what was said up to here stands.
                    await self._hang_up(call.call_id)
                    await self._drain(live, events)
                    break
        except asyncio.CancelledError:
            reader.cancel()
            await asyncio.shield(self._store(call, live, HeardState.LOST))
            raise
        reader.cancel()
        live.hearing.finish()
        await self._store(call, live, state)

    @staticmethod
    async def _drain(live: LiveCall, events: asyncio.Queue[Any]) -> None:
        """Hear what is still arriving after the hang-up, nothing sent back."""
        loop = asyncio.get_running_loop()
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(DRAIN_SECONDS):
                while (event := await events.get()) not in (_CLOSED, _LOST):
                    live.hearing.take(event, loop.time())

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
        self, call: service.OpenedInterviewCall, live: LiveCall, state: HeardState
    ) -> None:
        try:
            async with self._session_factory() as db:
                await service.store_hearing(
                    db,
                    Scope(db, call.hr_user_id),
                    call.interview_id,
                    call.call_id,
                    heard=live.hearing.heard(),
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
