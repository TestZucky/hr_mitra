"""The candidate's spoken interview, on OpenAI's side (D6, D21).

Two things, and only two:

- **A session the candidate's browser can open.** The browser talks to the
  realtime model directly over WebRTC, so nothing of ours sits in the audio
  path and no media server is needed. What it is handed is a **client secret**
  minted here per attempt: short-lived, good for that one session, and carrying
  the instructions and tools we set, our API key never reaches a browser.
- **A transcript of the candidate's own recording**, made here after the call.
  It is what the interview is scored from, **never a transcript the browser
  sends**: a page can be made to upload anything, and a forged transcript would
  otherwise move a candidate on to the physical interview by itself.

Behind a `Protocol`, chosen by `LLM_PROVIDER` like the text model, so the tests
never reach OpenAI and never spend anything.
"""

import logging
from dataclasses import dataclass
from typing import Annotated, Any, Protocol

import httpx2
from fastapi import Depends, Request
from openai import AsyncOpenAI, OpenAIError

from app.core.config import ConfigurationError, Settings

logger = logging.getLogger(__name__)

CLIENT_SECRETS_ENDPOINT = "https://api.openai.com/v1/realtime/client_secrets"

# How long a minted secret may be used to *open* the session. The session then
# runs on its own; this only bounds how long a leaked secret is worth anything.
SECRET_TTL_SECONDS = 120

# A transcription of five minutes of speech, and a mint: both are quick, and a
# provider that has said nothing for this long is not slow, it is gone.
REQUEST_TIMEOUT_SECONDS = 60.0


class VoiceError(Exception):
    """OpenAI would not open a session or transcribe a recording. The message is
    ours and says which; nothing from the request or the audio is in it."""


@dataclass(frozen=True, slots=True)
class OpenedSession:
    """What the browser needs to connect: the secret and the model it is for."""

    client_secret: str
    model: str


@dataclass(frozen=True, slots=True)
class Segment:
    """One stretch of the candidate's speech, in seconds from the recording's
    start, which is what places it under the question it answers."""

    start: float
    end: float
    text: str


class VoiceClient(Protocol):
    async def open_session(
        self, *, instructions: str, tools: list[dict[str, Any]]
    ) -> OpenedSession: ...

    async def transcribe(self, *, audio: bytes, file_name: str) -> list[Segment]: ...


class FakeVoiceClient:
    """**Tests only.** Opens nothing and transcribes whatever it was told to,
    and remembers what it was asked so a test can read the instructions back."""

    def __init__(self) -> None:
        self.segments: list[Segment] = []
        # What one file says instead, by the start of its name ("call"), for a
        # test where the two recordings of a call disagree.
        self.segments_of: dict[str, list[Segment]] = {}
        self.opened: list[dict[str, Any]] = []

    async def open_session(
        self, *, instructions: str, tools: list[dict[str, Any]]
    ) -> OpenedSession:
        self.opened.append({"instructions": instructions, "tools": tools})
        return OpenedSession(
            client_secret="ek_test_not_a_real_secret",  # noqa: S106 - a fake, for tests
            model="fake-realtime",
        )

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
        model: str,
        voice: str,
        transcription_model: str,
    ) -> None:
        self._http = http
        self._sdk = sdk
        self._model = model
        self._voice = voice
        self._transcription_model = transcription_model

    async def open_session(
        self, *, instructions: str, tools: list[dict[str, Any]]
    ) -> OpenedSession:
        """Mint a secret for one session configured **here**, not by the page:
        the instructions, the tools and how a turn ends are ours."""
        body = {
            "expires_after": {"anchor": "created_at", "seconds": SECRET_TTL_SECONDS},
            "session": {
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
                        # Understands a pause mid-thought as a pause, not the
                        # end of the answer, and lets the candidate interrupt.
                        # "high": on "medium" a short answer ("Yes, now is
                        # fine") left it unsure and it waited out ~4.7 s,
                        # measured; the reply itself takes under a second. **It never replies
                        # by itself**: the candidate's page asks for every
                        # reply, with the exact next line, so there is one
                        # reply per turn and no tool round trip before it.
                        "turn_detection": {
                            "type": "semantic_vad",
                            "eagerness": "high",
                            "create_response": False,
                            "interrupt_response": True,
                        },
                    },
                    "output": {"voice": self._voice},
                },
            },
        }
        try:
            response = await self._http.post(CLIENT_SECRETS_ENDPOINT, json=body)
            response.raise_for_status()
            secret = response.json()["value"]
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
        return OpenedSession(client_secret=str(secret), model=self._model)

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
        AsyncOpenAI(api_key=key, timeout=REQUEST_TIMEOUT_SECONDS),
        model=settings.openai_realtime_model,
        voice=settings.openai_realtime_voice,
        transcription_model=settings.openai_transcription_model,
    )


async def voice_of(request: Request) -> VoiceClient:
    """The process's one client, built at startup, as `llm_of` is."""
    voice: VoiceClient = request.app.state.voice
    return voice


Voice = Annotated[VoiceClient, Depends(voice_of)]
