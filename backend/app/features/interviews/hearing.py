"""What the server's own line into a live call makes of it (D21, 2026-09-28).

The candidate's page drives the call, and the browser uploads the recording,
so neither can be believed about what the candidate said: a page can be made
to upload a prepared recording and never join the call at all. The line into
the call hears the session itself, **as OpenAI heard it**, and this turns its
events into the candidate's words, each under the question asked before it.

Plumbing-free, so the rules can be tested without a call: `listener.py` feeds
it events, and the result is stored on the interview and scored.
"""

import re
from dataclasses import dataclass, field
from typing import Any

# The candidate's words, as OpenAI's transcription of the live audio heard them.
_TRANSCRIBED = "conversation.item.input_audio_transcription.completed"
_SPEECH_STARTED = "input_audio_buffer.speech_started"
_SPEECH_STOPPED = "input_audio_buffer.speech_stopped"
# The page asks for every reply, and tags the ones that ask a question.
_REPLY = "response.created"
# The reply finished, with what the interviewer actually said.
_REPLIED = "response.done"
# The page never changes the session once the server has opened it, so any
# change is somebody rewriting the interviewer's instructions from the page.
_SESSION_CHANGED = "session.updated"


@dataclass
class _Said:
    question: int | None
    start_ms: int | None = None
    end_ms: int | None = None
    text: str = ""


@dataclass
class Hearing:
    """One call, as heard. `take` every event in order; then `heard()`."""

    questions: list[str]
    tampered: bool = False
    _question: int | None = None
    _said: dict[str, _Said] = field(default_factory=dict)
    # A tagged reply not yet heard in full: its id, where the interview was
    # before it, and what the candidate began saying meanwhile.
    _pending: tuple[str, int | None, list[str]] | None = None

    def take(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == _SESSION_CHANGED:
            self.tampered = True
        elif kind == _REPLY:
            self._asking(event)
        elif kind == _REPLIED:
            self._replied(event)
        elif kind in (_SPEECH_STARTED, _SPEECH_STOPPED, _TRANSCRIBED):
            said = self._item(event)
            if said is None:
                return
            if kind == _SPEECH_STARTED:
                said.start_ms = _ms(event.get("audio_start_ms"))
            elif kind == _SPEECH_STOPPED:
                said.end_ms = _ms(event.get("audio_end_ms"))
            else:
                said.text = str(event.get("transcript") or "").strip()

    def heard(self) -> list[dict[str, Any]]:
        """Each stretch of the candidate's speech that had words in it, in the
        order spoken, with the question it came after (None before the first)."""
        return [
            {
                "question": said.question,
                "text": said.text,
                "startMs": said.start_ms,
                "endMs": said.end_ms,
            }
            for said in self._said.values()
            if said.text
        ]

    def _asking(self, event: dict[str, Any]) -> None:
        """A reply the page tagged as asking question `index`. Only moves the
        interview on: a tag is the page's word, so it places words under a
        question and nothing more, and one out of range is ignored."""
        metadata = (event.get("response") or {}).get("metadata") or {}
        if metadata.get("step") != "question":
            return
        try:
            index = int(metadata.get("index", ""))
        except (TypeError, ValueError):
            return
        if 0 <= index < len(self.questions):
            reply = (event.get("response") or {}).get("id")
            self._pending = (reply, self._question, []) if isinstance(reply, str) else None
            self._question = index

    def _replied(self, event: dict[str, Any]) -> None:
        """The tagged reply, as said. **Only a reply that asked its question
        moves the interview on**: one that asked a follow-up instead leaves
        what comes next under the question being followed up (measured live
        2026-09-29: six follow-ups on one question put every answer to them
        under the next, and they were scored against it). A reply with no
        transcript is taken at the page's word, as before."""
        response = event.get("response") or {}
        if self._pending is None or response.get("id") != self._pending[0]:
            return
        _, before, started = self._pending
        self._pending = None
        said = " ".join(
            str(part.get("transcript") or "")
            for item in response.get("output") or []
            for part in item.get("content") or []
        ).strip()
        if self._question is None or not said or sounds(said, self.questions[self._question]):
            return
        self._question = before
        for item_id in started:
            self._said[item_id].question = before

    def _item(self, event: dict[str, Any]) -> _Said | None:
        item_id = event.get("item_id")
        if not isinstance(item_id, str):
            return None
        if item_id not in self._said:
            # Placed under the question being asked when they began to speak.
            self._said[item_id] = _Said(question=self._question)
            if self._pending is not None:
                self._pending[2].append(item_id)
        return self._said[item_id]


def sounds(transcript: str, line: str) -> bool:
    """Whether a transcript says a line: most of its longer words, in any
    order. The page's own test (`sounds` in `callRules.ts`), so the server and
    the page agree on when a question was asked."""

    def words(text: str) -> list[str]:
        return [word for word in re.sub(r"[^a-z0-9 ]", " ", text.lower()).split() if len(word) > 3]

    heard = set(words(transcript))
    wanted = words(line)
    if not wanted:
        return True
    return sum(word in heard for word in wanted) / len(wanted) >= 0.6


def _ms(value: object) -> int | None:
    return value if isinstance(value, int) and value >= 0 else None
