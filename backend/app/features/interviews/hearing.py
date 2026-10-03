"""What the server's own line into a live call makes of it (D21, 2026-09-28).

The browser uploads the recording, so it cannot be believed about what the
candidate said: a page can be made to upload a prepared recording and never
join the call at all. The line into the call hears the session itself, **as
OpenAI heard it**, and this keeps what was said, in order:

- the candidate's words, each stretch under the question being asked when
  they began to speak;
- the interviewer's own words, so the HR can read the whole conversation and
  the scoring can check what she said;
- what happened on the call: why it ended.

A GPT-Live session (2026-10-03) sends both sides' words as a stream of pieces
with no "turn finished" marker, so a line is everything one side said until
the other speaks, or she goes quiet (`close_quiet`). Which question the
candidate is answering comes from her own words: a line of hers that says
most of a question is that question (`asks`).

Stored as every call has been since 2026-10-01, so the scoring and the pages
read calls from before and after alike. Plumbing-free, so the rules can be
tested without a call.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

# Both sides' words as GPT-Live hears and says them, in pieces.
HEARD = "session.input_transcript.delta"
SAID = "session.output_transcript.delta"

# Who said a stored line. The candidate's lines carry no role, as every call
# heard before 2026-10-01 stored them.
INTERVIEWER = "interviewer"
EVENT = "event"
# What happened: why the call ended. Calls before 2026-10-03 also noted each
# warning for going off topic.
OFF_TOPIC = "off_topic"
ENDED = "ended"

# Her line is over when she has said nothing for this long.
QUIET_SECONDS = 1.2


@dataclass
class _Line:
    candidate: bool
    question: int | None
    text: str = ""
    start_ms: int | None = None
    end_ms: int | None = None
    # When its last piece arrived, on the listener's clock, in seconds.
    last_at: float = 0.0


@dataclass
class Hearing:
    """One call, as heard. `take` every event in order; then `heard()`.

    `match` reads a finished line of hers and says which question it asks, if
    any; the candidate's words after it are filed under that question."""

    match: Callable[[str], int | None] = lambda _: None
    # The question being asked, by position.
    question: int | None = None
    _lines: list[dict[str, Any]] = field(default_factory=list)
    _open: _Line | None = None

    def take(self, event: dict[str, Any], at: float) -> str | None:
        """A piece of either side's words, `at` seconds into the call. Returns
        a line of hers that this piece finished, if any."""
        kind = event.get("type")
        if kind not in (HEARD, SAID):
            return None
        piece = str(event.get("delta") or "")
        candidate = kind == HEARD
        finished = None
        if self._open is not None and self._open.candidate != candidate:
            finished = self._close()
        if self._open is None:
            self._open = _Line(
                candidate=candidate,
                question=self.question,
                start_ms=_ms(event.get("start_ms")),
            )
        line = self._open
        line.text += piece
        line.end_ms = _ms(event.get("end_ms")) or line.end_ms
        line.last_at = at
        return finished

    def close_quiet(self, at: float) -> str | None:
        """Her line, once she has gone quiet: returned, as `take` would."""
        line = self._open
        if line is None or line.candidate or at - line.last_at < QUIET_SECONDS:
            return None
        return self._close()

    def finish(self) -> None:
        """The call is over: whatever line is open is kept."""
        self._close()

    def note(self, kind: str, **details: Any) -> None:
        self._close()
        self._lines.append({"role": EVENT, "kind": kind, **details})

    def heard(self) -> list[dict[str, Any]]:
        """Everything kept, in order: the candidate's stretches that had words
        in them, with the question they came after (None before the first),
        the interviewer's lines, and what happened. The line still open
        included."""
        lines = list(self._lines)
        if self._open is not None and self._open.text.strip():
            lines.append(_stored(self._open))
        return lines

    def _close(self) -> str | None:
        """Keep the open line. One of hers is read for the question it asks,
        so what the candidate says next is filed under it."""
        line, self._open = self._open, None
        if line is None or not line.text.strip():
            return None
        if line.candidate:
            self._lines.append(_stored(line))
            return None
        said = " ".join(line.text.split())
        asked = self.match(said)
        if asked is not None:
            self.question = asked
            line.question = asked
        self._lines.append(_stored(line))
        return said


def _stored(line: _Line) -> dict[str, Any]:
    text = " ".join(line.text.split())
    if not line.candidate:
        return {"role": INTERVIEWER, "question": line.question, "text": text}
    return {"question": line.question, "text": text, "startMs": line.start_ms, "endMs": line.end_ms}


def candidate_lines(heard: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The candidate's own words, out of everything a call heard."""
    return [line for line in heard or [] if line.get("role") is None]


def off_topic_count(heard: list[dict[str, Any]] | None) -> int:
    """Warnings for going off topic, on a call from before 2026-10-03."""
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


def overlap(said: str, line: str) -> float:
    """How much of a line's longer words a reply said, 0 to 1, run together
    so "Mitra Labs" heard as "MitraLabs" still counts."""
    heard = re.sub(r"[^a-z0-9]", "", said.lower())
    wanted = [word for word in re.sub(r"[^a-z0-9 ]", " ", line.lower()).split() if len(word) > 3]
    if not wanted:
        return 1.0
    return sum(word in heard for word in wanted) / len(wanted)


_SAYS_AI = re.compile(r"\bA\.?I\b")
_SAYS_RECORDED = re.compile(r"record", re.IGNORECASE)


def discloses(said: str) -> bool:
    """Whether a line says she is an AI and that the call is recorded: the
    disclosure the opening carries, which must be heard before any question."""
    return bool(_SAYS_AI.search(said) and _SAYS_RECORDED.search(said))


def _ms(value: object) -> int | None:
    return value if isinstance(value, int) and value >= 0 else None
