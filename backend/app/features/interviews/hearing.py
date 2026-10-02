"""What the server's own line into a live call makes of it (D21, 2026-09-28).

The browser uploads the recording, so it cannot be believed about what the
candidate said: a page can be made to upload a prepared recording and never
join the call at all. The line into the call hears the session itself, **as
OpenAI heard it**, and this keeps what was said, in order:

- the candidate's words, each stretch under the question being asked when
  they began to speak (the one `next_question` last gave, `conductor.py`);
- the interviewer's own words (2026-10-01), so the HR can read the whole
  conversation and the scoring can check what she said;
- what happened on the call: a warning for going off topic, and why it ended.

Plumbing-free, so the rules can be tested without a call.
"""

from dataclasses import dataclass, field
from typing import Any

# The candidate's words, as OpenAI's transcription of the live audio heard
# them. Public: the conductor holds a decision until this has arrived.
TRANSCRIBED = "conversation.item.input_audio_transcription.completed"
_SPEECH_STARTED = "input_audio_buffer.speech_started"
_SPEECH_STOPPED = "input_audio_buffer.speech_stopped"

# Who said a stored line. The candidate's lines carry no role, as every call
# heard before 2026-10-01 stored them.
INTERVIEWER = "interviewer"
EVENT = "event"
# What happened: a warning for going off topic, and why the call ended.
OFF_TOPIC = "off_topic"
ENDED = "ended"


@dataclass
class _Said:
    question: int | None
    start_ms: int | None = None
    end_ms: int | None = None
    text: str = ""
    # The transcription has arrived: empty text then means nothing was said
    # (an echo, a breath), not "not known yet".
    done: bool = False


@dataclass
class Hearing:
    """One call, as heard. `take` every event in order; then `heard()`."""

    # The question being asked, by position, set as each one is given.
    question: int | None = None
    _lines: list[_Said | dict[str, Any]] = field(default_factory=list)
    _said: dict[str, _Said] = field(default_factory=dict)

    def take(self, event: dict[str, Any]) -> None:
        """The candidate's speech: where a stretch began and ended, and what
        was in it."""
        kind = event.get("type")
        if kind not in (_SPEECH_STARTED, _SPEECH_STOPPED, TRANSCRIBED):
            return
        said = self._item(event)
        if said is None:
            return
        if kind == _SPEECH_STARTED:
            said.start_ms = _ms(event.get("audio_start_ms"))
        elif kind == _SPEECH_STOPPED:
            said.end_ms = _ms(event.get("audio_end_ms"))
        else:
            said.text = str(event.get("transcript") or "").strip()
            said.done = True

    def interviewer_said(self, text: str) -> None:
        if text.strip():
            self._lines.append({"role": INTERVIEWER, "question": self.question, "text": text})

    def note(self, kind: str, **details: Any) -> None:
        self._lines.append({"role": EVENT, "kind": kind, **details})

    def candidate_since_interviewer(self) -> str | None:
        """What the candidate has said since her last line, or None while any
        of it is still being transcribed: not known yet is not "nothing".
        Transcribed and empty is "" and really is nothing (2026-10-03)."""
        words: list[str] = []
        for line in reversed(self._lines):
            if isinstance(line, dict):
                if line.get("role") == INTERVIEWER:
                    break
                continue
            if not line.done:
                return None
            if line.text:
                words.append(line.text)
        return " ".join(reversed(words))

    def heard(self) -> list[dict[str, Any]]:
        """Everything kept, in order: the candidate's stretches that had words
        in them, with the question they came after (None before the first),
        the interviewer's lines, and what happened."""
        lines: list[dict[str, Any]] = []
        for line in self._lines:
            if isinstance(line, dict):
                lines.append(line)
            elif line.text:
                lines.append(
                    {
                        "question": line.question,
                        "text": line.text,
                        "startMs": line.start_ms,
                        "endMs": line.end_ms,
                    }
                )
        return lines

    def _item(self, event: dict[str, Any]) -> _Said | None:
        item_id = event.get("item_id")
        if not isinstance(item_id, str):
            return None
        if item_id not in self._said:
            # Placed under the question being asked when they began to speak.
            said = _Said(question=self.question)
            self._said[item_id] = said
            self._lines.append(said)
        return self._said[item_id]


def candidate_lines(heard: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The candidate's own words, out of everything a call heard."""
    return [line for line in heard or [] if line.get("role") is None]


def off_topic_count(heard: list[dict[str, Any]] | None) -> int:
    return sum(
        1 for line in heard or [] if line.get("role") == EVENT and line.get("kind") == OFF_TOPIC
    )


def ended_because(heard: list[dict[str, Any]] | None) -> str | None:
    """Why the call ended, if it said, from the last note of it."""
    reasons = [
        line.get("reason")
        for line in heard or []
        if line.get("role") == EVENT and line.get("kind") == ENDED
    ]
    return str(reasons[-1]) if reasons and reasons[-1] else None


def _ms(value: object) -> int | None:
    return value if isinstance(value, int) and value >= 0 else None
