"""The server's side of a live call (D21, 2026-10-01).

**She decides silently, then speaks in the server's words.** Each time the
candidate finishes a turn, this asks the interviewer for a decision with no
voice at all: one tool, `next_question`, `wait` (the answer is still coming:
nothing said), `reply` (a repeat, or an answer about the role, in words she
writes), `off_topic` or `end_interview`.
Only then is her spoken reply asked for, with the exact words: the opening, a
question, her own reply, a warning, a goodbye. Measured live on 2026-10-01:
left to reply by herself and call tools as she went, she spoke her thinking
aloud ("let me think how to handle that") however she was told not to, and a
note handed over too early made her skip the salary question. Deciding with no
voice, there is nothing to hear until the words are ours.

Code also holds what she must not get wrong:

- **The agenda** (`agenda.py`) only moves forward, so a question is never
  asked twice and none is skipped; "end, completed" before the closing moves
  on instead; a question she was told to ask and did not is asked again.
- **Every question covered** (2026-10-03). "Sorry?" gets the question again
  rather than the next one, and before the closing, a question with no answer
  is gone back to, once, while there is time.
- **The disclosure first.** No question is given until she has been heard
  saying she is an AI and that the call is recorded.
- **No loops.** Two replies of her own on a question at most, then it moves on.
- **Time.** Two minutes before the end, her next line says so; at the end, a
  goodbye and the hang-up. A question with no move on for a while is moved on;
  a candidate who says nothing is checked on, twice at most.
- **Nobody else talks to her.** A session changed, or a note, a tool's answer
  or typed text put into the conversation by anybody but this server, is the
  page rewriting her brief: the call is ended (`tampered`).

Plumbing-free: `take` an event or `tick` the clock, and send back what it
returns. `listener.py` does the sending and the hanging up.
"""

import json
import secrets
from dataclasses import dataclass, field
from typing import Any

from app.features.interviews import script
from app.features.interviews.agenda import (
    VOICE,
    Agenda,
    Step,
    answered,
    answerish,
    asks,
    declined,
    discloses,
    greets_back,
    sounds,
    wants_repeat,
)
from app.features.interviews.hearing import (
    ENDED,
    OFF_TOPIC,
    TRANSCRIBED,
    Hearing,
    candidate_lines,
)

# The goodbye is said before the call is hung up; the page usually closes it
# first, the moment her voice stops. This is for a page that does not.
GOODBYE_SECONDS = 10.0
# Her next line says so this long before the end.
SHORT_OF_TIME_SECONDS = 120
# A question with no move on for this long is moved on.
STALL_SECONDS = 150.0
# The closing, given and never followed by an end, is said goodbye to after this.
CLOSING_SECONDS = 90.0
# Quiet this long after she finished a reply, and she checks they can hear.
SILENCE_SECONDS = 20.0
MAX_CHECK_INS = 2
# Replies of her own on one question, a follow-up and a repeat, before it moves on.
MAX_REPLIES = 2
# Unanswered questions are gone back to before the closing only with at least
# this long left: a question and its answer.
REVISIT_SECONDS = 60
# How long a decision waits for the turn's transcript. Decided deaf, the
# greeting back was missed and empty turns were answered (2026-10-02); past
# this, the transcript is taken as lost and she decides with what there is.
TRANSCRIPT_WAIT_SECONDS = 1.5
# Why the call ended when time ran out.
TIME_UP = "time_up"

_SHORT_OF_TIME = "Just so you know, we have about two minutes left."
_TIME_IS_UP = (
    f"{VOICE} The time is up. In one short sentence, thank them for their time, say the "
    "hiring team will be in touch, and say goodbye. Say nothing else."
)
_GOODBYE = {
    script.COMPLETED: f"{VOICE} In one short sentence, thank them for their time, say the "
    "hiring team will be in touch, and say goodbye. Say nothing else.",
    script.NOT_A_GOOD_TIME: f"{VOICE} In one short sentence, tell them kindly they can open "
    "the same link again later, and say goodbye. Say nothing else.",
}

# Her replies, by what they are for, so a reply's end is read the right way.
_DECIDE = "decide"
_SAY = "say"
# How the page ends a call (`useInterviewCall.ts`): sends the recording, or
# keeps the link working.
_COMPLETED_PAGE = "completed"
_PAUSED_PAGE = "paused"
# OpenAI's limit on one metadata value.
_METADATA_VALUE = 500

_ITEM_EVENTS = ("conversation.item.added", "conversation.item.created", "conversation.item.done")


@dataclass
class Conductor:
    agenda: Agenda
    max_seconds: int
    # Her first line, word for word: said wrong, it is said again in the
    # server's words (2026-10-02, a greeting improvised and one doubled).
    greeting: str | None = None
    hearing: Hearing = field(default_factory=Hearing)
    tampered: bool = False
    # Why the call ended, once it has.
    ended: str | None = None
    # When to hang up, in seconds from the start, once the call is to end.
    hang_up_at: float | None = None
    _ours: set[str] = field(default_factory=set)
    _replying: bool = False
    # The candidate finished a turn while she was replying: decide after.
    _turn_waiting: bool = False
    _bye_after_reply: bool = False
    _warned_short: bool = False
    _short_due: bool = False
    _time_up: bool = False
    _served_at: float | None = None
    _nudged: bool = False
    _closed_at: float | None = None
    _quiet_since: float | None = None
    _check_ins: int = 0
    # Her last decision was a wait: quiet after it is read against the turn
    # she waited on, not checked in on (eval 2026-10-02).
    _waiting: bool = False
    # When a decision held for the turn's transcript goes ahead without it.
    _decide_due: float | None = None
    _speaking: bool = False
    # The AI and recording disclosure has been heard: no question before it.
    _disclosed: bool = False
    # Her first line, the greeting, has been said. A turn before it is not an
    # answer to anything (2026-10-02: a "hello" over the connection was
    # decided on, and she said she could not hear them instead of greeting).
    _greeted: bool = False
    # The line her reply in flight must say, and the reply asked for it.
    _must_say: str | None = None
    _must_say_reply: dict[str, Any] | None = None
    _must_say_step: Step | None = None
    _said_again: bool = False
    # Kept back until the reply asking the question has been said.
    _note_due: str | None = None
    _replies_here: int = 0
    _last_reply: str = ""
    _empty_decisions: int = 0
    # A line she must say was cut off by the candidate before it was heard:
    # the next move on says it again instead (2026-10-01, a question cut off
    # by a candidate still talking was skipped).
    _unheard: Step | None = None
    # Questions gone back to before the closing, by position: once each.
    _revisited: set[int] = field(default_factory=set)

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
            return self._done(event.get("response") or {}, at)
        elif kind == "input_audio_buffer.speech_started":
            self._speaking, self._quiet_since, self._check_ins = True, None, 0
            # More speech: a decision held for the last turn's transcript
            # belongs to this turn now, whose commit will raise it again.
            self._decide_due = None
        elif kind == "input_audio_buffer.speech_stopped":
            self._speaking = False
        elif kind == "input_audio_buffer.committed":
            # The candidate finished a turn: she decides what follows, once
            # their words are in.
            if self.ended is not None or self._bye_after_reply or not self._greeted:
                return []
            if self._replying:
                self._turn_waiting = True
                return []
            return self._turn_finished(at)
        elif (
            kind == TRANSCRIBED
            # The words a held decision was waiting for.
            and self._decide_due is not None
            and not self._replying
            and self.ended is None
        ):
            return self._turn_finished(at)
        return []

    def _turn_finished(self, at: float) -> list[dict[str, Any]]:
        """Her decision on a finished turn, held until its words are known:
        decided deaf, the greeting back was missed and an echo of her own
        voice was answered with "sorry, I didn't catch that" (2026-10-02)."""
        said = self.hearing.candidate_since_interviewer()
        if said is None:
            # Still being transcribed: a moment's wait, not forever (`tick`).
            self._decide_due = at + TRANSCRIPT_WAIT_SECONDS
            return []
        self._decide_due = None
        if not said.strip():
            # A turn with no words in it: an echo, a breath, room noise.
            # Nothing happened; keep listening.
            return []
        return [self._decide()]

    def tick(self, at: float) -> list[dict[str, Any]]:
        """The clock, `at` seconds in. Returns what to send."""
        if self.hang_up_at is not None:
            return []
        if not self._time_up and at >= self.max_seconds:
            self._time_up = True
            self._end(TIME_UP)
            self._bye_after_reply = True
            # Hung up even if the goodbye never comes back.
            self.hang_up_at = at + GOODBYE_SECONDS * 2
            cancel = [{"type": "response.cancel"}] if self._replying else []
            return [*cancel, self._reply(_TIME_IS_UP, ending=_COMPLETED_PAGE)]
        if (
            not self._warned_short
            and self.max_seconds > SHORT_OF_TIME_SECONDS
            and at >= self.max_seconds - SHORT_OF_TIME_SECONDS
        ):
            # Said at the start of her next line, not over the candidate.
            self._warned_short = self._short_due = True
        if self.ended is not None or self._replying:
            return []
        if self._decide_due is not None and at >= self._decide_due:
            # The transcript never came (failed, or slower than its wait):
            # she decides with what there is, as every call once did.
            self._decide_due = None
            return [self._decide()]
        if (
            self._served_at is not None
            and not self._nudged
            and self.agenda.question is not None
            and at - self._served_at >= STALL_SECONDS
        ):
            self._nudged = True
            return [self._say(self._advance(at))]
        if self._closed_at is not None and at - self._closed_at >= CLOSING_SECONDS:
            self._end(script.COMPLETED)
            self._bye_after_reply = True
            return [self._reply(_GOODBYE[script.COMPLETED], ending=_COMPLETED_PAGE)]
        if (
            self._quiet_since is not None
            and not self._speaking
            and at - self._quiet_since >= SILENCE_SECONDS
        ):
            said = self.hearing.candidate_since_interviewer() or ""
            if self._waiting and self.agenda.question is not None and answerish(said):
                # She waited on an answer-like turn and nothing more came for
                # a while: the answer was in fact finished, however it read
                # when they stopped. Moving on, never a check-in: "can you
                # hear me" to a candidate who had answered looped the
                # question (eval 2026-10-02, Q5 asked four times).
                self._quiet_since = None
                return [self._say(self._advance(at))]
            if self._check_ins < MAX_CHECK_INS:
                self._check_ins += 1
                self._quiet_since = None
                line = self.agenda.current_line
                again = f' then ask again, briefly: "{line}"' if line else ""
                return [
                    self._reply(
                        f"{VOICE} The candidate has been quiet. In one short sentence, check "
                        f"they can hear you,{again}"
                    )
                ]
        return []

    def _done(self, response: dict[str, Any], at: float) -> list[dict[str, Any]]:
        self._replying = False
        output = response.get("output") or []
        kind = (response.get("metadata") or {}).get("kind")
        if kind == _DECIDE:
            sends = self._decided(
                [item for item in output if item.get("type") == "function_call"], at
            )
        else:
            sends = self._spoke(response, at)
        if (
            self._turn_waiting
            and self.ended is None
            and not self._bye_after_reply
            and not any(event["type"] == "response.create" for event in sends)
        ):
            self._turn_waiting = False
            sends.append(self._decide())
        return sends

    def _spoke(self, response: dict[str, Any], at: float) -> list[dict[str, Any]]:
        """A spoken reply ended: hers in our words, or the greeting."""
        said = " ".join(
            str(part.get("transcript") or "")
            for item in response.get("output") or []
            if item.get("type") == "message"
            for part in item.get("content") or []
        ).strip()
        self.hearing.interviewer_said(said)
        first = not self._greeted
        self._greeted = True
        self._disclosed = self._disclosed or discloses(said)
        if self._bye_after_reply:
            if self.hang_up_at is None:
                self.hang_up_at = at + GOODBYE_SECONDS
            return []
        completed = response.get("status") == "completed"
        if first and completed and self.greeting is not None and not sounds(said, self.greeting):
            # The greeting is the one reply the page asks for, spoken from
            # the brief; said wrong (improvised, "I can't hear you" to a
            # noise, measured live), it is said again, scripted, once.
            return [self._reply(f'{VOICE} Say exactly: "{self.greeting}" Say nothing else.')]
        if (
            completed
            and self._must_say is not None
            and self._must_say_reply is not None
            and not sounds(said, self._must_say)
            and not self._said_again
        ):
            # Told to say it and did not: once more, the same words.
            self._said_again = True
            return [self._must_say_reply]
        if (
            not completed
            and self._must_say is not None
            and self._must_say_step is not None
            and not sounds(said, self._must_say)
        ):
            self._unheard = self._must_say_step
        self._must_say = self._must_say_reply = self._must_say_step = None
        sends = []
        if self._note_due:
            sends.append(self._note(self._note_due))
            self._note_due = None
        # Quiet is counted from a reply she finished, not one the candidate
        # talked over: they are the one speaking then.
        self._quiet_since = at if completed else None
        return sends

    def _decided(self, calls: list[dict[str, Any]], at: float) -> list[dict[str, Any]]:
        """Her silent decision: answer it, then ask for the reply it calls for."""
        if not calls:
            # No tool: asked once more, then the call moves on rather than wait.
            self._empty_decisions += 1
            if self._empty_decisions == 1:
                return [self._decide()]
            self._empty_decisions = 0
            return [self._say(self._advance(at))]
        self._empty_decisions = 0
        call = calls[0]
        name = call.get("name")
        arguments = _arguments(call.get("arguments"))
        # Past the last question, wanting to go is the interview done, not
        # paused: measured 2026-10-01, "Is it over?" after the salary answer
        # ended the call as not a good time, and every answer was lost.
        asked_all = self.agenda.served >= len(self.agenda.questions)
        if (
            name == script.END_INTERVIEW
            and arguments.get("reason") == script.NOT_A_GOOD_TIME
            and not asked_all
        ):
            self._end(script.NOT_A_GOOD_TIME)
            self._bye_after_reply = True
            step = Step(answer={"ok": True}, say=_GOODBYE[script.NOT_A_GOOD_TIME], ends=True)
        elif name == script.OFF_TOPIC:
            step = self.agenda.wandered()
            self.hearing.note(OFF_TOPIC, count=self.agenda.off_topic)
            if step.ends:
                self._end(script.ENDED_OFF_TOPIC)
                self._bye_after_reply = True
        elif name == script.WAIT:
            # The candidate has not finished answering: nothing is said, and
            # their next turn is decided on as every turn is. Quiet after a
            # wait moves a finished answer on (`tick`); the check-ins and the
            # stall timer still cover a call that is truly stuck.
            self._quiet_since = at
            self._waiting = True
            return [self._answer(str(call.get("call_id") or ""), {"ok": True})]
        elif name == script.REPLY and str(arguments.get("text") or "").strip():
            text = str(arguments["text"]).strip()
            if (
                self._replies_here >= MAX_REPLIES
                or text == self._last_reply
                or self._they_answered()
            ):
                # A third reply, the same one again, or a reply to a turn
                # that definitely finished the question (no follow-ups,
                # 2026-10-02): the call moves on.
                step = self._advance(at)
            else:
                self._replies_here += 1
                self._last_reply = text
                step = Step(
                    answer={"ok": True}, say=f'{VOICE} Say exactly: "{text}" Say nothing else.'
                )
        elif self._asked_to_hear_it_again():
            # Moving on over "Sorry?" skipped the question for good (measured
            # live 2026-10-03): it is asked again, word for word, instead.
            self._replies_here += 1
            step = self.agenda.ask_again()
        else:
            # next_question, "end, completed" before the closing, or anything
            # else: the agenda moves on, and decides when the call is over.
            step = self._advance(at)
        return [self._answer(str(call.get("call_id") or ""), step.answer), self._say(step)]

    def _asked_to_hear_it_again(self) -> bool:
        """Whether the candidate's last turn asked for the question again and
        the question has no answer yet, so moving on would skip it. Twice at
        most, as her own replies are; past that, the closing goes back to it."""
        index = self.agenda.question
        said = self.hearing.candidate_since_interviewer()
        return (
            index is not None
            and said is not None
            and wants_repeat(said)
            and self._replies_here < MAX_REPLIES
            and not answered(self._said_under(index))
        )

    def _said_under(self, index: int) -> list[str]:
        """Each of the candidate's turns heard under the question at `index`."""
        return [
            str(item.get("text") or "")
            for item in candidate_lines(self.hearing.heard())
            if item.get("question") == index
        ]

    def unanswered(self) -> list[int]:
        """The questions given so far that the candidate has not answered, by
        position: how the call makes sure every question was covered."""
        given = min(max(self.agenda.served, 0), len(self.agenda.questions))
        return [index for index in range(given) if not answered(self._said_under(index))]

    def _they_answered(self) -> bool:
        """Whether the candidate's last turn definitely finished the question,
        so a reply of hers is a remark and the call moves on instead. During
        a question, only a decline ("I don't know"): anything longer may be an
        answer still coming, and a reply of hers then ("go on", the missing
        half of the salary answer) must not skip the question (2026-10-02).
        After the closing, anything but a question of theirs means they have
        none ("No questions, thank you." got the role's details, 2026-10-02).
        Not known yet (still being transcribed) is left to her."""
        said = self.hearing.candidate_since_interviewer()
        if said is None or not said.strip():
            return False
        if self.agenda.question is not None:
            return declined(said)
        return self.agenda.closed and not asks(said)

    def _advance(self, at: float) -> Step:
        """The next step of the agenda: the opening again while the
        disclosure is still unheard, and a line cut off before it was heard,
        again, before anything new."""
        # A greeting back ("how are you?") is read from what was heard: her
        # reply is written blind and cannot see it (2026-10-02).
        greeted_back = greets_back(self.hearing.candidate_since_interviewer() or "")
        if self.agenda.served == 0 and not self._disclosed:
            return self.agenda.opening_again(greeted_back=greeted_back)
        if self._unheard is not None:
            step, self._unheard = self._unheard, None
            return step
        step = self._revisit(at) or self.agenda.next(greeted_back=greeted_back)
        self.hearing.question = self.agenda.question
        self._replies_here, self._last_reply = 0, ""
        if self.agenda.question is not None:
            self._served_at, self._nudged = at, False
        elif self.agenda.closed and self._closed_at is None:
            self._closed_at = at
        if step.ends:
            self._end(script.COMPLETED)
            self._bye_after_reply = True
        return step

    def _revisit(self, at: float) -> Step | None:
        """Before the closing, a question with no answer, asked again, once
        each, while there is time (2026-10-03): every question is covered by
        the end, whatever moved the call on past it."""
        if self.agenda.served != len(self.agenda.questions):
            return None
        if at > self.max_seconds - REVISIT_SECONDS:
            return None
        left = [index for index in self.unanswered() if index not in self._revisited]
        if not left:
            return None
        self._revisited.add(left[0])
        return self.agenda.revisit(left[0])

    def _say(self, step: Step) -> dict[str, Any]:
        """Her spoken reply for `step`, in our words."""
        say = step.say
        if self._short_due and not step.ends:
            self._short_due = False
            say = say.replace(VOICE, f'{VOICE} Begin by saying: "{_SHORT_OF_TIME}"', 1)
        question = step.answer.get("question")
        reply = self._reply(
            say,
            question=question if isinstance(question, int) else None,
            text=step.line,
            ending=self._page_ending() if step.ends else None,
        )
        self._must_say, self._must_say_reply, self._said_again = step.line, reply, False
        self._must_say_step = step if step.line else None
        self._note_due = step.note
        self._quiet_since = None
        self._waiting = False
        return reply

    def _page_ending(self) -> str:
        """How the page ends the call: it sends the recording unless the
        candidate asked to come back later."""
        return _PAUSED_PAGE if self.ended == script.NOT_A_GOOD_TIME else _COMPLETED_PAGE

    def _check_item(self, item: dict[str, Any]) -> None:
        """Anything put into the conversation but the candidate's voice and her
        own replies is this server's, by id. Anybody else's is the page
        writing to her."""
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

    def _answer(self, call_id: str, answer: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "conversation.item.create",
            "item": {
                "id": self._id(),
                "type": "function_call_output",
                "call_id": call_id,
                "output": json.dumps(answer),
            },
        }

    @staticmethod
    def _decide() -> dict[str, Any]:
        """Her decision on what follows: one tool, and no voice."""
        return {
            "type": "response.create",
            "response": {
                "tool_choice": "required",
                "output_modalities": ["text"],
                "metadata": {"by": "server", "kind": _DECIDE},
            },
        }

    @staticmethod
    def _reply(
        instructions: str,
        *,
        question: int | None = None,
        text: str | None = None,
        ending: str | None = None,
    ) -> dict[str, Any]:
        """A spoken reply in our words, with no tool in it. **Tagged for the
        candidate's page**, which reads only these: the question it asks, by
        number and words, and whether the call ends after it, and how."""
        metadata = {"by": "server", "kind": _SAY}
        if question is not None:
            metadata["question"] = str(question)
            metadata["text"] = (text or "")[:_METADATA_VALUE]
        if ending is not None:
            metadata["ending"] = ending
        return {
            "type": "response.create",
            "response": {
                "instructions": instructions,
                "tool_choice": "none",
                "metadata": metadata,
                # **Said without seeing the conversation** (2026-10-01): asked
                # for a warning, she answered the off-topic question first
                # ("Paris is the capital of France.") in 2 of 20 eval calls.
                # A reply that cannot see the question cannot answer it; it
                # still joins the conversation, so her decisions know it.
                "input": [],
                "conversation": "auto",
            },
        }


def _arguments(raw: object) -> dict[str, Any]:
    try:
        parsed = json.loads(str(raw or "{}"))
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}
