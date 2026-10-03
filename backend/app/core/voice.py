"""The candidate's spoken interview, on OpenAI's side (D6, D21).

Three things:

- **A call the candidate's browser joins, opened here.** The browser talks to
  the realtime model directly over WebRTC, so nothing of ours sits in the audio
  path and no media server is needed, but **the call is opened by this
  server**, from the browser's offer, with our key and our instructions (the
  "unified interface"). The browser never holds a key, so it cannot open a
  second session on our account.
- **A line into that call** (the "sideband"): the server listens to the same
  session the candidate is on and hears what they said as OpenAI heard it,
  can see the page try to change the session, can hang up, and **talks to the
  interviewer on it** (2026-10-01): it answers her tool calls with the next
  question and tells her when time is short. **The interview is scored from
  this, never from anything the browser sends**: a page can be made to upload
  anything (measured 2026-09-28).
- **A transcript of an uploaded recording**, for a call the line could not
  hear, whose result then goes to the HR rather than moving anybody.

Behind a `Protocol`, chosen by `LLM_PROVIDER` like the text model, so the tests
never reach OpenAI and never spend anything.
"""

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Annotated, Any, Protocol

import httpx2
import websockets
from fastapi import Depends, Request
from openai import AsyncOpenAI, OpenAIError

from app.core.config import ConfigurationError, Settings

logger = logging.getLogger(__name__)

CALLS_ENDPOINT = "https://api.openai.com/v1/realtime/calls"
SIDEBAND_URL = "wss://api.openai.com/v1/realtime?call_id={call_id}"

# Opening a call: quick, and a provider that has said nothing for this long
# is not slow, it is gone.
REQUEST_TIMEOUT_SECONDS = 60.0
# A transcription of up to ten minutes of speech: longer, and on the worker,
# where nobody is waiting on it.
TRANSCRIPTION_TIMEOUT_SECONDS = 120.0


class VoiceError(Exception):
    """OpenAI would not open a session or transcribe a recording. The message is
    ours and says which; nothing from the request or the audio is in it."""


@dataclass(frozen=True, slots=True)
class OpenedCall:
    """A call OpenAI has opened: the answer the browser connects with, and the
    id this server listens to and hangs up by."""

    answer_sdp: str
    call_id: str


@dataclass(frozen=True, slots=True)
class Segment:
    """One stretch of the candidate's speech, in seconds from the recording's
    start, which is what places it under the question it answers."""

    start: float
    end: float
    text: str


class VoiceClient(Protocol):
    async def open_call(
        self,
        *,
        offer_sdp: str,
        instructions: str,
        tools: list[dict[str, Any]],
        replies_by_itself: bool = False,
    ) -> OpenedCall: ...

    def listen(self, call_id: str) -> AsyncIterator[dict[str, Any]]: ...

    async def send(self, call_id: str, event: dict[str, Any]) -> None: ...

    async def hang_up(self, call_id: str) -> None: ...

    async def transcribe(self, *, audio: bytes, file_name: str) -> list[Segment]: ...


@dataclass
class FakeVoiceClient:
    """**Tests only.** Opens nothing: a call's line yields the `events` it was
    given, transcripts are whatever it was told, and everything asked of it is
    remembered so a test can read it back."""

    segments: list[Segment] = field(default_factory=list)
    # What one file says instead, by the start of its name ("call"), for a
    # test where the two recordings of a call disagree.
    segments_of: dict[str, list[Segment]] = field(default_factory=dict)
    # What the line into a call hears, in order; empty is a line that opens
    # and closes at once. `line_fails` is a line that cannot be opened.
    events: list[dict[str, Any]] = field(default_factory=list)
    line_fails: bool = False
    opened: list[dict[str, Any]] = field(default_factory=list)
    sent: list[dict[str, Any]] = field(default_factory=list)
    hung_up: list[str] = field(default_factory=list)

    async def open_call(
        self,
        *,
        offer_sdp: str,
        instructions: str,
        tools: list[dict[str, Any]],
        replies_by_itself: bool = False,
    ) -> OpenedCall:
        self.opened.append(
            {
                "offer": offer_sdp,
                "instructions": instructions,
                "tools": tools,
                "replies_by_itself": replies_by_itself,
            }
        )
        return OpenedCall(answer_sdp="v=0 fake answer", call_id=f"rtc_fake_{len(self.opened)}")

    async def listen(self, call_id: str) -> AsyncIterator[dict[str, Any]]:
        if self.line_fails:
            raise VoiceError("the line into the call could not be opened")
        for event in self.events:
            if call_id in self.hung_up:
                return
            yield event

    async def send(self, call_id: str, event: dict[str, Any]) -> None:
        self.sent.append(event)

    async def hang_up(self, call_id: str) -> None:
        self.hung_up.append(call_id)

    async def transcribe(self, *, audio: bytes, file_name: str) -> list[Segment]:
        for prefix, segments in self.segments_of.items():
            if file_name.startswith(prefix):
                return list(segments)
        return list(self.segments)


class OpenAiVoiceClient:
    """The real one. Takes its clients rather than building them, like
    `OpenAiLlmClient`, so a test can hand in a transport that answers without a
    network."""

    def __init__(
        self,
        http: httpx2.AsyncClient,
        sdk: AsyncOpenAI,
        *,
        key: str,
        model: str,
        voice: str,
        transcription_model: str,
        call_transcription_model: str,
        vad_eagerness: str = "high",
    ) -> None:
        self._http = http
        self._sdk = sdk
        self._key = key
        self._model = model
        self._voice = voice
        self._transcription_model = transcription_model
        self._call_transcription_model = call_transcription_model
        self._vad_eagerness = vad_eagerness
        # Each call's open line, for `send`: the same socket `listen` reads.
        self._lines: dict[str, websockets.ClientConnection] = {}

    async def open_call(
        self,
        *,
        offer_sdp: str,
        instructions: str,
        tools: list[dict[str, Any]],
        replies_by_itself: bool = False,
    ) -> OpenedCall:
        """Open the call from the browser's offer, configured **here**, not by
        the page: the instructions, the tools and how a turn ends are ours, and
        so is the key. Returns OpenAI's answer for the browser, and the call's
        id from the `Location` header, which only this server ever learns."""
        session: dict[str, Any] = {
            "type": "realtime",
            "model": self._model,
            "instructions": instructions,
            "tools": tools,
            "tool_choice": "auto",
            # Short replies are the brief as much as the instructions are:
            # a cap on what one turn can cost and how long it can talk.
            "max_output_tokens": 1024,
            "audio": {
                "input": {
                    "noise_reduction": {"type": "near_field"},
                    # What the line into the call reads the candidate's
                    # words from, as OpenAI heard them.
                    # English only: a short noise heard as another
                    # language ("그게") was taken for an answer.
                    "transcription": {
                        "model": self._call_transcription_model,
                        "language": "en",
                    },
                    # Understands a pause mid-thought as a pause, not the
                    # end of the answer, and lets the candidate interrupt.
                    # Eagerness "high" by default: on "medium" a short
                    # answer ("Yes, now is fine") left it unsure and it
                    # waited out ~4.7 s, measured; the reply itself takes
                    # under a second. A setting since 2026-10-03
                    # (OPENAI_REALTIME_VAD_EAGERNESS), to try calmer
                    # commits without a deploy.
                    # Guided calls: **she never replies by herself**: this
                    # server asks, on its line, for a silent decision after
                    # each turn and then for her reply in its words
                    # (2026-10-01, `conductor.py`). Simple calls
                    # (2026-10-03, `simple_call.py`): she replies by herself
                    # from one prompt, about a second sooner each turn.
                    "turn_detection": {
                        "type": "semantic_vad",
                        "eagerness": self._vad_eagerness,
                        "create_response": replies_by_itself,
                        "interrupt_response": True,
                    },
                },
                "output": {"voice": self._voice},
            },
        }
        try:
            response = await self._http.post(
                CALLS_ENDPOINT,
                files={"sdp": (None, offer_sdp), "session": (None, json.dumps(session))},
            )
            response.raise_for_status()
            call_id = response.headers["location"].rstrip("/").rsplit("/", 1)[-1]
            answer = response.text
        except httpx2.HTTPStatusError as exc:
            logger.warning(
                "the realtime session was refused",
                extra={"event": "voice.session_refused", "status": exc.response.status_code},
            )
            raise VoiceError(
                f"OpenAI refused the session with HTTP {exc.response.status_code}"
            ) from None
        except (httpx2.HTTPError, KeyError, ValueError) as exc:
            logger.warning(
                "the realtime session could not be opened",
                extra={"event": "voice.session_failed", "cause": type(exc).__name__},
            )
            raise VoiceError("OpenAI could not be reached to open the session") from None
        if not call_id.startswith("rtc_") or not answer:
            raise VoiceError("OpenAI opened the call without an id or an answer")
        return OpenedCall(answer_sdp=answer, call_id=call_id)

    async def listen(self, call_id: str) -> AsyncIterator[dict[str, Any]]:
        """Every event of the call, as the server's own line into it hears
        them, until the call ends. **Our key, not the page's**: only a call
        this account opened can be listened to."""
        try:
            async with websockets.connect(
                SIDEBAND_URL.format(call_id=call_id),
                additional_headers={"Authorization": f"Bearer {self._key}"},
                open_timeout=REQUEST_TIMEOUT_SECONDS,
            ) as line:
                self._lines[call_id] = line
                try:
                    async for raw in line:
                        yield json.loads(raw)
                finally:
                    self._lines.pop(call_id, None)
        except websockets.ConnectionClosed:
            return
        except (OSError, websockets.InvalidHandshake, TimeoutError, ValueError) as exc:
            logger.warning(
                "the line into a call could not be opened",
                extra={"event": "voice.line_failed", "cause": type(exc).__name__},
            )
            raise VoiceError("OpenAI could not be reached to listen to the call") from None

    async def send(self, call_id: str, event: dict[str, Any]) -> None:
        """Say something to the session on the call's open line: a tool's
        answer, a note to the interviewer, a request to reply."""
        line = self._lines.get(call_id)
        if line is None:
            raise VoiceError("the call's line is not open")
        try:
            await line.send(json.dumps(event))
        except websockets.ConnectionClosed:
            raise VoiceError("the call's line closed") from None

    async def hang_up(self, call_id: str) -> None:
        """End the call for everybody on it. A call already over is not an error."""
        try:
            response = await self._http.post(f"{CALLS_ENDPOINT}/{call_id}/hangup")
            if response.status_code not in (200, 404):
                response.raise_for_status()
        except httpx2.HTTPError as exc:
            logger.warning(
                "a call could not be hung up",
                extra={"event": "voice.hang_up_failed", "cause": type(exc).__name__},
            )
            raise VoiceError("OpenAI could not be reached to end the call") from None

    async def transcribe(self, *, audio: bytes, file_name: str) -> list[Segment]:
        """The candidate's side, with a start and end per stretch of speech."""
        try:
            answer = await self._sdk.audio.transcriptions.create(
                model=self._transcription_model,
                file=(file_name, audio),
                language="en",
                response_format="verbose_json",
                timestamp_granularities=["segment"],
            )
        except OpenAIError as exc:
            logger.warning(
                "the recording could not be transcribed",
                extra={"event": "voice.transcription_failed", "cause": type(exc).__name__},
            )
            raise VoiceError("OpenAI could not transcribe the recording") from None
        return [
            Segment(start=float(item.start), end=float(item.end), text=item.text.strip())
            for item in (answer.segments or [])
            if item.text.strip()
        ]


def create_voice_client(settings: Settings) -> VoiceClient:
    """The client this instance uses, chosen once from configuration, like
    `create_llm_client`, whose checks on the key it shares."""
    if settings.llm_provider == "fake":
        return FakeVoiceClient()
    if settings.openai_api_key is None or not settings.openai_api_key.get_secret_value():
        raise ConfigurationError("LLM_PROVIDER is openai but OPENAI_API_KEY is not set")
    key = settings.openai_api_key.get_secret_value()
    return OpenAiVoiceClient(
        httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {key}"}, timeout=REQUEST_TIMEOUT_SECONDS
        ),
        AsyncOpenAI(api_key=key, timeout=TRANSCRIPTION_TIMEOUT_SECONDS),
        key=key,
        model=settings.openai_realtime_model,
        voice=settings.openai_realtime_voice,
        transcription_model=settings.openai_transcription_model,
        call_transcription_model=settings.openai_call_transcription_model,
        vad_eagerness=settings.openai_realtime_vad_eagerness,
    )


async def voice_of(request: Request) -> VoiceClient:
    """The process's one client, built at startup, as `llm_of` is."""
    voice: VoiceClient = request.app.state.voice
    return voice


Voice = Annotated[VoiceClient, Depends(voice_of)]
