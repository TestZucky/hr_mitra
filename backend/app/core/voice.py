"""The candidate's spoken interview, on OpenAI's side (D6, D21).

Three things:

- **A call the candidate's browser joins, opened here.** Since 2026-10-03 a
  GPT-Live session (`gpt-live-1`): full duplex, so she listens while she
  speaks and handles pauses, interruptions and "mm-hm"s herself. The browser
  talks to it directly over WebRTC, so nothing of ours sits in the audio path,
  but **the session is opened by this server**, from the browser's offer,
  with our key, our instructions and the voice. The browser never holds a
  key, so it cannot open a second session on our account.
- **A line into that call** (the "sideband"): the server hears both sides'
  words as OpenAI heard them, and steers the call on it: starts the greeting,
  adds an instruction (time is short, a question was missed), and ends the
  session. **The interview is scored from this, never from anything the
  browser sends**: a page can be made to upload anything (measured
  2026-09-28). Only this line can send commands; the browser's data channel
  only receives.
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

SESSIONS_ENDPOINT = "https://api.openai.com/v1/live/sessions"
SIDEBAND_URL = "wss://api.openai.com/v1/live/sessions/{call_id}/attach"

# What the line into a call is sent and never needs: the audio both ways,
# about two hundred events a second, each a block of base64.
_AUDIO_EVENTS = ('"session.input_audio.append"', '"session.output_audio.delta"')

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
    """A session OpenAI has opened: the answer the browser connects with, and
    the session's id, which this server listens to and ends it by."""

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
    async def open_call(self, *, offer_sdp: str, instructions: str, voice: str) -> OpenedCall: ...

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

    async def open_call(self, *, offer_sdp: str, instructions: str, voice: str) -> OpenedCall:
        self.opened.append({"offer": offer_sdp, "instructions": instructions, "voice": voice})
        return OpenedCall(answer_sdp="v=0 fake answer", call_id=f"live_fake_{len(self.opened)}")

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
        transcription_model: str,
    ) -> None:
        self._http = http
        self._sdk = sdk
        self._key = key
        self._model = model
        self._transcription_model = transcription_model
        # Each call's open line, for `send`: the same socket `listen` reads.
        self._lines: dict[str, websockets.ClientConnection] = {}

    async def open_call(self, *, offer_sdp: str, instructions: str, voice: str) -> OpenedCall:
        """Open the session from the browser's offer, configured **here**, not
        by the page: the instructions, the voice and the key are ours. Returns
        OpenAI's answer for the browser, and the session's id, which only this
        server ever learns. Not stored by OpenAI: the call is ours to keep."""
        body = {
            "session": {
                "model": self._model,
                "instructions": instructions,
                "audio": {"output": {"voice": voice}},
                "store": False,
            },
            "transport": {"type": "webrtc", "sdp": offer_sdp},
        }
        try:
            response = await self._http.post(SESSIONS_ENDPOINT, json=body)
            response.raise_for_status()
            opened = response.json()
            call_id = str(opened["session"]["id"])
            answer = str(opened["transport"]["sdp"])
        except httpx2.HTTPStatusError as exc:
            logger.warning(
                "the live session was refused",
                extra={"event": "voice.session_refused", "status": exc.response.status_code},
            )
            raise VoiceError(
                f"OpenAI refused the session with HTTP {exc.response.status_code}"
            ) from None
        except (httpx2.HTTPError, KeyError, TypeError, ValueError) as exc:
            logger.warning(
                "the live session could not be opened",
                extra={"event": "voice.session_failed", "cause": type(exc).__name__},
            )
            raise VoiceError("OpenAI could not be reached to open the session") from None
        if not call_id.startswith("live_") or not answer:
            raise VoiceError("OpenAI opened the session without an id or an answer")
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
                        # The audio itself, both ways, many times a second:
                        # not read here, so not decoded (2026-10-03).
                        if any(kind in raw[:120] for kind in _AUDIO_EVENTS):
                            continue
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
        """A command on the call's open line: something for her to say, an
        instruction, or the end of the session."""
        line = self._lines.get(call_id)
        if line is None:
            raise VoiceError("the call's line is not open")
        try:
            await line.send(json.dumps(event))
        except websockets.ConnectionClosed:
            raise VoiceError("the call's line closed") from None

    async def hang_up(self, call_id: str) -> None:
        """End the session for everybody on it, on its own line. A call whose
        line is already closed is over, which is not an error."""
        line = self._lines.get(call_id)
        if line is None:
            return
        try:
            await line.send(json.dumps({"type": "session.close"}))
        except websockets.ConnectionClosed:
            return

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
        model=settings.openai_live_model,
        transcription_model=settings.openai_transcription_model,
    )


async def voice_of(request: Request) -> VoiceClient:
    """The process's one client, built at startup, as `llm_of` is."""
    voice: VoiceClient = request.app.state.voice
    return voice


Voice = Annotated[VoiceClient, Depends(voice_of)]
