"""The server's side of a simple call (2026-10-03, `INTERVIEW_STYLE=simple`).

**She runs the call by herself**, from one prompt with the candidate's
questions, the role and the rules (`script.simple_instructions`), and replies
the moment the candidate stops, about a second a turn against two to five
when this server decided every turn (`conductor.py`). Tried in a notebook on
the same candidate first: every question asked in order, off-topic handled
the way a person would.

The server still holds what she must not get wrong, from its line into the
call, sending nothing on an ordinary turn:

- **Which question each answer is under**, from her own words: a line that
  says most of a question is that question, so the scoring files every answer
  where it belongs.
- **Every question asked.** When she reaches the closing with one never asked,
  she is told to ask it first, once each, while there is time.
- **Time.** Two minutes before the end she is told so; at the end, a goodbye
  and the hang-up.
- **The hang-up**, after her goodbye (`end_call`), or after a closing nobody
  answers.
- **Nobody else talks to her**: anything put into the conversation by anybody
  but her and this server ends the call (`tampered`), as on a guided call.

Plumbing-free, like the conductor: `take` an event or `tick` the clock, and
send back what it returns. `listener.py` does the sending and the hanging up.
"""

import json
import secrets
from dataclasses import dataclass, field
from typing import Any

from app.features.interviews import script
from app.features.interviews.agenda import VOICE, overlap
from app.features.interviews.conductor import (
    CLOSING_SECONDS,
    GOODBYE_SECONDS,
    REVISIT_SECONDS,
    SHORT_OF_TIME_SECONDS,
    TIME_UP,
)
from app.features.interviews.hearing import ENDED, Hearing

# Most of a question's longer words in one of her lines: she asked it.
ASKED = 0.6

_ITEM_EVENTS = ("conversation.item.added", "conversation.item.created", "conversation.item.done")
_SAY = "say"
_COMPLETED_PAGE = "completed"
_PAUSED_PAGE = "paused"

_SHORT_OF_TIME = (
    "About two minutes are left in the call. Mention it briefly in your next turn, and keep the "
    "remaining questions short."
)
_TIME_IS_UP = (
    f"{VOICE} The time is up. In one short sentence, thank them for their time, say the "
    "hiring team will be in touch, and say goodbye. Say nothing else."
)
_GOODBYE = (
    f"{VOICE} In one short sentence, thank them for their time, say the hiring team will be in "
    "touch, and say goodbye. Say nothing else."
)


@dataclass
class SimpleCall:
    questions: list[str]
    max_seconds: int
    hearing: Hearing = field(default_factory=Hearing)
    tampered: bool = False
    # Why the call ended, once it has.
    ended: str | None = None
    # When to hang up, in seconds from the start, once the call is to end.
    hang_up_at: float | None = None
    # The questions she has been heard asking, by position.
    asked: set[int] = field(default_factory=set)
    _ours: set[str] = field(default_factory=set)
    _replying: bool = False
    _warned_short: bool = False
    _time_up: bool = False
    _closed_at: float | None = None
    # Questions she was told to ask at the closing: once each.
    _reminded: set[int] = field(default_factory=set)

    def take(self, event: dict[str, Any], at: float) -> list[dict[str, Any]]:
        """One event from the call, `at` seconds in. Returns what to send."""
        kind = event.get("type")
        self.hearing.take(event)
        if kind == "session.updated":
            self.tampered = True
        elif kind in _ITEM_EVENTS:
            self._check_item(event.get("item") or {})
        elif kind == "response.created":
            self._replying = True
        elif kind == "response.done":
            self._replying = False
            return self._done(event.get("response") or {}, at)
        return []

    def tick(self, at: float) -> list[dict[str, Any]]:
        """The clock, `at` seconds in. Returns what to send."""
        if self.hang_up_at is not None:
            return []
        if not self._time_up and at >= self.max_seconds:
            self._time_up = True
            self._end(TIME_UP)
            # Hung up even if the goodbye never comes back.
            self.hang_up_at = at + GOODBYE_SECONDS * 2
            cancel = [{"type": "response.cancel"}] if self._replying else []
            return [*cancel, self._reply(_TIME_IS_UP, ending=_COMPLETED_PAGE)]
        if (
            not self._warned_short
            and self.max_seconds > SHORT_OF_TIME_SECONDS
            and at >= self.max_seconds - SHORT_OF_TIME_SECONDS
        ):
            self._warned_short = True
            return [self._note(_SHORT_OF_TIME)]
        if (
            self._closed_at is not None
            and self.ended is None
            and not self._replying
            and at - self._closed_at >= CLOSING_SECONDS
        ):
            # The closing, never followed by her goodbye: said for her.
            self._end(script.COMPLETED)
            self.hang_up_at = at + GOODBYE_SECONDS * 2
            return [self._reply(_GOODBYE, ending=_COMPLETED_PAGE)]
        return []

    def _done(self, response: dict[str, Any], at: float) -> list[dict[str, Any]]:
        """A reply of hers ended: what she said, and whether she hung up."""
        output = response.get("output") or []
        said = " ".join(
            str(part.get("transcript") or "")
            for item in output
            if item.get("type") == "message"
            for part in item.get("content") or []
        ).strip()
        if said:
            question = self._question_in(said)
            if question is not None:
                self.asked.add(question)
                # Her line and the answers after it go under that question.
                self.hearing.question = question
            elif self._closes(said):
                self.hearing.question = None
            self.hearing.interviewer_said(said)
        if self.ended is not None:
            return []
        ended = next(
            (
                item
                for item in output
                if item.get("type") == "function_call" and item.get("name") == script.END_CALL
            ),
            None,
        )
        if ended is not None:
            return self._hang_up_after(said, ended, at)
        if said and self._closes(said):
            if self._closed_at is None:
                self._closed_at = at
            return self._ask_what_was_missed(at)
        return []

    def _question_in(self, said: str) -> int | None:
        """The question a line of hers asks, by position: the one most of
        whose words it says."""
        scores = [overlap(said, question) for question in self.questions]
        best = max(range(len(scores)), key=scores.__getitem__, default=None)
        return best if best is not None and scores[best] >= ASKED else None

    @staticmethod
    def _closes(said: str) -> bool:
        return "questions for the team" in said.lower()

    def _ask_what_was_missed(self, at: float) -> list[dict[str, Any]]:
        """At the closing, a question she never asked, asked first, once each,
        while there is time for it."""
        if at > self.max_seconds - REVISIT_SECONDS:
            return []
        missed = [
            index
            for index in range(len(self.questions))
            if index not in self.asked and index not in self._reminded
        ]
        if not missed:
            return []
        self._reminded.add(missed[0])
        self._closed_at = None
        question = self.questions[missed[0]]
        return [
            self._reply(
                f'{VOICE} Say: "Sorry, before that, one more question." Then say exactly: '
                f'"{question}" Say nothing else.'
            )
        ]

    def _hang_up_after(self, said: str, call: dict[str, Any], at: float) -> list[dict[str, Any]]:
        """She called `end_call`: the call ends after her goodbye. Wanting to
        stop once every question was asked is the interview done, not paused
        (2026-10-01, as on a guided call)."""
        reason = _reason(call.get("arguments"))
        if reason == script.NOT_A_GOOD_TIME and len(self.asked) == len(self.questions):
            reason = script.COMPLETED
        self._end(reason)
        if said:
            self.hang_up_at = at + GOODBYE_SECONDS
            return []
        # Hung up without a word: the goodbye is said for her first.
        self.hang_up_at = at + GOODBYE_SECONDS * 2
        ending = _PAUSED_PAGE if reason == script.NOT_A_GOOD_TIME else _COMPLETED_PAGE
        return [self._reply(_GOODBYE, ending=ending)]

    def _check_item(self, item: dict[str, Any]) -> None:
        """Anything put into the conversation but the candidate's voice, her
        own replies and calls, and this server's notes, is the page writing to
        her."""
        if item.get("id") in self._ours:
            return
        written = item.get("role") in ("system", "developer")
        answered = item.get("type") == "function_call_output"
        typed = item.get("role") == "user" and any(
            part.get("type") == "input_text" for part in item.get("content") or []
        )
        if written or answered or typed:
            self.tampered = True

    def _end(self, reason: str) -> None:
        if self.ended is None:
            self.ended = reason
            self.hearing.note(ENDED, reason=reason)

    def _id(self) -> str:
        item_id = f"srv{secrets.token_hex(8)}"
        self._ours.add(item_id)
        return item_id

    def _note(self, text: str) -> dict[str, Any]:
        return {
            "type": "conversation.item.create",
            "item": {
                "id": self._id(),
                "type": "message",
                "role": "system",
                "content": [{"type": "input_text", "text": text}],
            },
        }

    @staticmethod
    def _reply(instructions: str, *, ending: str | None = None) -> dict[str, Any]:
        """A spoken reply in our words, tagged for the page when the call ends
        after it, as a guided call's are."""
        metadata = {"by": "server", "kind": _SAY}
        if ending is not None:
            metadata["ending"] = ending
        return {
            "type": "response.create",
            "response": {
                "instructions": instructions,
                "tool_choice": "none",
                "metadata": metadata,
            },
        }


def _reason(raw: object) -> str:
    """Why she hung up, from her call's arguments: completed unless she said
    the candidate wants to talk later."""
    try:
        arguments = json.loads(raw) if isinstance(raw, str) else {}
    except ValueError:
        arguments = {}
    reason = arguments.get("reason") if isinstance(arguments, dict) else None
    return script.NOT_A_GOOD_TIME if reason == script.NOT_A_GOOD_TIME else script.COMPLETED
