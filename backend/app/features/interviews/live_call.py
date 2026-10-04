"""The server's side of a live call (2026-10-03).

**She runs the call by herself**, from one prompt (`script.instructions`), on
a GPT-Live session: full duplex, so pauses, interruptions and "mm-hm"s are
hers to handle, as a person's on a phone call are. Tried on a real candidate
first, against the call this server used to conduct turn by turn (two to
five seconds a reply, questions lost when the candidate talked over her).

The server listens on its own line into the call and steps in only for what
she must not get wrong:

- **The greeting.** A session waits for someone to speak; she is told to
  start the moment the candidate's page is on the line.
- **Which question each answer is under**, from her own words
  (`hearing.py`), so the scoring files every answer where it belongs.
- **Every question asked.** When she reaches the closing with one never asked,
  she is told to ask it first, once each, while there is time.
- **Time.** Two minutes before the end she is told so, quietly; at the end,
  she says goodbye and the session ends.
- **What she cannot answer.** Asked something the prompt does not cover,
  GPT-Live hands it to this server (`session.delegation.created`; a session
  opened without a `delegation` setting delegates to its client) and waits,
  filling the gap with "let me put that together" until an answer comes.
  None ever will, so each one is answered at once: she says she is here for
  the interview and carries on (2026-10-04, a candidate's last two minutes
  went on waiting).
- **The end.** After her goodbye the session is closed, and why is kept: a
  goodbye before any question is the candidate asking to talk later, which
  leaves the link working.

Plumbing-free: `take` an event or `tick` the clock, and send back what it
returns. `listener.py` does the sending and the closing.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.features.interviews import script
from app.features.interviews.hearing import ENDED, Hearing, overlap

# Most of a question's longer words in one of her lines: she asked it.
ASKED = 0.6
# After her goodbye, long enough for it to finish playing.
GOODBYE_SECONDS = 4.0
# Her goodbye at the time limit: long enough to say it, if she is mid-line.
TIME_UP_SECONDS = 15.0
# The quiet note, this long before the end.
SHORT_OF_TIME_SECONDS = 120
# A question she missed is asked at the closing only with this long left.
MISSED_SECONDS = 60

_STARTED = "session.started"
_DELEGATED = "session.delegation.created"
_GOODBYE = re.compile(r"\bgood\s*-?\s*bye\b", re.IGNORECASE)
_CLOSING = "questions for the team"

_GREET = "The candidate is on the line now. Greet them and start the call, as instructed."
_SHORT_OF_TIME = (
    "About two minutes are left in the call. Mention it briefly, and keep the remaining "
    "questions short."
)
_NOT_HERS = (
    f'There is nothing to look up. Say: "{script.NOT_HERS_TO_ANSWER}" Then carry on with the '
    "call where you left off."
)
_TIME_IS_UP = (
    "The time for this call is up. Stop where you are, thank the candidate, say the hiring team "
    'will get back to them, and end with "Goodbye, have a nice day."'
)


@dataclass
class LiveCall:
    questions: list[str]
    max_seconds: int
    hearing: Hearing = field(default_factory=Hearing)
    # Why the call ended, once it has.
    ended: str | None = None
    # When to close the session, in seconds from the start, once it is to end.
    hang_up_at: float | None = None
    # The questions she has been heard asking, by position.
    asked: set[int] = field(default_factory=set)
    _greeted: bool = False
    _warned_short: bool = False
    _time_up: bool = False
    # Questions she was told to ask at the closing: once each.
    _reminded: set[int] = field(default_factory=set)

    def __post_init__(self) -> None:
        self.hearing.match = self._question_in

    def take(self, event: dict[str, Any], at: float) -> list[dict[str, Any]]:
        """One event from the call, `at` seconds in. Returns what to send."""
        if event.get("type") == _STARTED and not self._greeted:
            self._greeted = True
            return [_say(_GREET)]
        if event.get("type") == _DELEGATED:
            # Answered on the delegation itself: that is what she is waiting on.
            delegation = event.get("delegation") or {}
            return [_say(_NOT_HERS, delegation_id=delegation.get("id"))]
        said = self.hearing.take(event, at)
        return self._her_line(said, at) if said else []

    def tick(self, at: float) -> list[dict[str, Any]]:
        """The clock, `at` seconds in. Returns what to send."""
        said = self.hearing.close_quiet(at)
        sends = self._her_line(said, at) if said else []
        if self.hang_up_at is not None:
            return sends
        if not self._time_up and at >= self.max_seconds:
            self._time_up = True
            self._end(script.TIME_UP)
            self.hang_up_at = at + TIME_UP_SECONDS
            return [*sends, _say(_TIME_IS_UP)]
        if (
            not self._warned_short
            and self.max_seconds > SHORT_OF_TIME_SECONDS
            and at >= self.max_seconds - SHORT_OF_TIME_SECONDS
        ):
            self._warned_short = True
            sends.append(_instruct(_SHORT_OF_TIME))
        return sends

    def _her_line(self, said: str, at: float) -> list[dict[str, Any]]:
        """A finished line of hers: her goodbye ends the call, and the
        closing comes after every question."""
        if _GOODBYE.search(said):
            if self.ended is None:
                # Goodbye before any question: they asked to talk later.
                self._end(script.COMPLETED if self.asked else script.NOT_A_GOOD_TIME)
            if self.hang_up_at is None:
                self.hang_up_at = at + GOODBYE_SECONDS
            return []
        if _CLOSING in said.lower() and self.ended is None:
            return self._ask_what_was_missed(at)
        return []

    def _question_in(self, said: str) -> int | None:
        """The question a line of hers asks, by position: the one most of
        whose words it says."""
        scores = [overlap(said, question) for question in self.questions]
        best = max(range(len(scores)), key=scores.__getitem__, default=None)
        if best is None or scores[best] < ASKED:
            return None
        self.asked.add(best)
        return best

    def _ask_what_was_missed(self, at: float) -> list[dict[str, Any]]:
        """At the closing, a question she never asked, asked first, once each,
        while there is time for it."""
        if at > self.max_seconds - MISSED_SECONDS:
            return []
        missed = [
            index
            for index in range(len(self.questions))
            if index not in self.asked and index not in self._reminded
        ]
        if not missed:
            return []
        self._reminded.add(missed[0])
        return [
            _say(
                'Before they answer, say: "Sorry, before that, one more question." Then ask '
                f'exactly: "{self.questions[missed[0]]}" After their answer, go back to the '
                "closing."
            )
        ]

    def _end(self, reason: str) -> None:
        if self.ended is None:
            self.ended = reason
            self.hearing.note(ENDED, reason=reason)


def _say(content: str, delegation_id: str | None = None) -> dict[str, Any]:
    """Something for her to say now; with `delegation_id`, the answer to the
    question she handed over."""
    return {
        "type": "session.commentary.append",
        "delegation_id": delegation_id,
        "content": content,
    }


def _instruct(content: str) -> dict[str, Any]:
    """An instruction for the rest of the call, said nothing about now."""
    return {"type": "session.instructions.append", "delegation_id": None, "content": content}
