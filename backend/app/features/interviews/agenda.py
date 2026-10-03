"""The call's agenda, held by code (D21, 2026-10-01).

The interviewer runs the conversation; this holds what she says at each step
and in what order. She asks for it with `next_question` when the candidate
has answered, and **code gives the exact words**: the opening (the AI and
recording disclosure, and whether now is a good time), each question, then
the closing. **It only moves forward**, so a question is never asked twice
because a reply was worded differently, and none is skipped.

Each step is three things: what her tool call is answered with (the question
and its number, which the candidate's page shows), a standing note of the
question she is on and what to do with its answer, and the exact words for her
next reply. Measured live on 2026-10-01: handed the question as a tool's
answer and told to "say what it gives you", she read it out as "The line you
gave me is: …" and skipped the warnings; told exactly what to say for that one
reply, she says it.

It also keeps count of questions that had nothing to do with the interview:
three warnings, and the call ends on the fourth (agreed 2026-10-01).

Plumbing-free: `conductor.py` turns these steps into events on the call.
"""

import re
from dataclasses import dataclass, field
from typing import Any

OFF_TOPIC_WARNINGS = 3

# Every reply the server asks for begins with this: a reply's own
# instructions replace her brief for that reply.
VOICE = (
    "You are Maya, the AI interviewer on this call. Speak English, naturally, warmly and "
    "briefly. Never mention tools, notes, lines, or that you are reading anything. For this "
    "reply, say only what is given here, whatever earlier notes in the conversation said."
)

_PLAIN_THEN = "When they have answered, call next_question."
_OPENING_NOTE = (
    "Once you have asked whether now is a good time: if it is, call next_question. If not, "
    'call end_interview with reason "not_a_good_time".'
)
_CLOSING_NOTE = (
    "Once you have asked whether they have questions for the team: answer what you can about "
    "the role from what you know about it; for anything else, say the hiring team will get "
    "back to them. When they have no more questions, call end_interview with reason "
    '"completed".'
)
_WARNING = (
    "Sorry, I can only talk about this interview and the role. That's warning {count} of "
    "{warnings}; {later}."
)
_ENDED_OFF_TOPIC = (
    "I'm sorry, I have to end the call now, as we kept moving away from the interview. The "
    "hiring team will be in touch. Goodbye."
)


_SAYS_AI = re.compile(r"\bA\.?I\b")
_SAYS_RECORDED = re.compile(r"record", re.IGNORECASE)

# The candidate greeting back ("I'm good, how are you?"): her replies are
# written blind (`conductor._reply`, input: []), so she cannot see it herself;
# code reads it from what was heard and tells her to answer it (2026-10-02,
# a candidate who asked how she was got the opening read at them instead).
_GREETS_BACK = re.compile(
    r"\bhow (are|about) you\b|\bhow('s| is| are) (it going|things)\b"
    r"|\bhow (have|'ve) you been\b|\b(and|what about) (you|yourself)\b",
    re.IGNORECASE,
)


def greets_back(said: str) -> bool:
    """Whether the candidate's turn asks how she is, as people answer a
    greeting: then her next line answers it before anything else."""
    return bool(_GREETS_BACK.search(said))


def discloses(said: str) -> bool:
    """Whether a line says she is an AI and that the call is recorded: the
    disclosure the opening carries, which must be heard before any question."""
    return bool(_SAYS_AI.search(said) and _SAYS_RECORDED.search(said))


@dataclass(frozen=True, slots=True)
class Step:
    # What her tool call is answered with.
    answer: dict[str, Any]
    # The exact words of her next reply, as that reply's instructions.
    say: str
    # Kept in the conversation: the question she is on and what to do next.
    note: str | None = None
    # Whether that reply ends the call: no tool, then goodbye.
    ends: bool = False
    # A line that must be heard in that reply, said again if it was not: the
    # opening and the questions (2026-10-01, the salary question went unsaid).
    line: str | None = None


@dataclass
class Agenda:
    opening: str
    questions: list[str]
    closing: str
    # Positions in `questions` that are technical (no follow-up since 2026-10-02).
    technical: list[int] = field(default_factory=list)
    # What to do with an answer, by position: the salary question's hike cap.
    notes: dict[int, str] = field(default_factory=dict)
    # How far it has got: -1 nothing yet, 0 the opening, k the question at
    # k - 1, len(questions) + 1 the closing, and past that, done.
    served: int = -1
    off_topic: int = 0
    # A question gone back to before the closing because it was never
    # answered (2026-10-03), by position; None when not going back.
    revisiting: int | None = None

    @property
    def question(self) -> int | None:
        """The question being asked, by position, or None before the first
        and after the last."""
        if self.revisiting is not None:
            return self.revisiting
        index = self.served - 1
        return index if 0 <= index < len(self.questions) else None

    @property
    def closed(self) -> bool:
        """Whether the closing has been given: there is nothing left to ask."""
        return self.served > len(self.questions)

    @property
    def ended_off_topic(self) -> bool:
        return self.off_topic > OFF_TOPIC_WARNINGS

    @property
    def current_line(self) -> str | None:
        """What she last asked, to ask again: the opening, a question, or the
        closing."""
        if self.served == 0:
            return self.opening
        index = self.question
        if index is not None:
            return self.questions[index]
        return self.closing if self.closed else None

    def next(self, *, greeted_back: bool = False) -> Step:
        """The next step. `greeted_back`: the candidate asked how she is,
        which only the step serving the opening answers."""
        self.revisiting = None
        if self.served > len(self.questions):
            return Step(
                answer={"done": True},
                say=f"{VOICE} In one short sentence, thank them for their time, say the hiring "
                "team will be in touch, and say goodbye.",
                ends=True,
            )
        self.served += 1
        if self.served == 0:
            return self.opening_again(greeted_back=greeted_back)
        index = self.question
        if index is None:
            return Step(
                answer={},
                say=_exactly(self.closing, acknowledge=True),
                note=_CLOSING_NOTE,
                line=self.closing,
            )
        question = self.questions[index]
        then = self.notes.get(index)
        # No follow-ups (2026-10-02): the call is short, and a follow-up is
        # a question the candidate never sees on the page.
        then = f"{then} Then call next_question." if then else _PLAIN_THEN
        return Step(
            answer={"question": index + 1, "of": len(self.questions), "text": question},
            say=_exactly(question, acknowledge=True),
            note=f'You are on question {index + 1} of {len(self.questions)}: "{question}". {then}',
            line=question,
        )

    def revisit(self, index: int) -> Step:
        """A question asked before and never answered, asked again before the
        closing (2026-10-03: a candidate's "sorry?" was taken as the answer
        and the question was never heard again). Only once every question has
        been given: `next` then serves the closing."""
        self.revisiting = index
        question = self.questions[index]
        return Step(
            answer={"question": index + 1, "of": len(self.questions), "text": question},
            say=f"{VOICE} First say briefly that before you finish you would like to come "
            f'back to one question. Then say exactly: "{question}" Say nothing else.',
            note=f"You are back on question {index + 1} of {len(self.questions)}: "
            f'"{question}". {_PLAIN_THEN}',
            line=question,
        )

    def ask_again(self) -> Step:
        """The question being asked, again, word for word: they asked to hear
        it again rather than answering it."""
        question = self.questions[self.question] if self.question is not None else ""
        return Step(
            answer={"ok": True},
            say=f'{VOICE} Say "Sure." and then say exactly: "{question}" Say nothing else.',
            line=question,
        )

    def opening_again(self, *, greeted_back: bool = False) -> Step:
        """The opening, said first or again (it was not heard in full, and no
        question comes before it is). The reply is written blind, so what to
        answer first is spelled out here: a greeting back gets greeted back."""
        first = (
            "First say briefly that you are doing well and thank them for asking, like "
            '"I\'m doing well, thanks for asking!".'
            if greeted_back
            else "First answer what they just said in a few words, like a person would "
            '(to "I\'m good", "Glad to hear it.").'
        )
        return Step(
            answer={},
            say=f"{VOICE} {first} Then say exactly, keeping every part of it: "
            f'"{self.opening}" Say nothing else.',
            note=_OPENING_NOTE,
            line=self.opening,
        )

    def wandered(self) -> Step:
        """A question that was not about the interview: a warning and the last
        question again, or on the fourth, the end of the call."""
        self.off_topic += 1
        if self.ended_off_topic:
            return Step(
                answer={"end": "off_topic"},
                say=_exactly(_ENDED_OFF_TOPIC, refuse=True),
                ends=True,
            )
        later = (
            "next time I'll have to end the call"
            if self.off_topic == OFF_TOPIC_WARNINGS
            else "after three I'll have to end the call"
        )
        warning = _WARNING.format(count=self.off_topic, warnings=OFF_TOPIC_WARNINGS, later=later)
        # The question again in the same exact line: told to "then ask again",
        # she sometimes stopped after the warning (measured live 2026-10-01).
        again = f" {self.current_line}" if self.current_line else ""
        # Measured live 2026-10-01: told only to say the warning, she answered
        # the question instead ("The capital of France is Paris."). So it is a
        # line that must be heard, and she is told not to answer.
        return Step(
            answer={"warning": self.off_topic, "of": OFF_TOPIC_WARNINGS},
            say=_exactly(f"{warning}{again}", refuse=True),
            line=warning,
        )


def _exactly(line: str, *, acknowledge: bool = False, refuse: bool = False) -> str:
    first = (
        'First acknowledge their answer in two or three words, like "Okay." or "Thanks, '
        'noted.", never praising it. Then say exactly: '
        if acknowledge
        else "Do not answer what they asked, not even in part. Say exactly: "
        if refuse
        else "Say exactly: "
    )
    return f'{VOICE} {first}"{line}" Say nothing else.'


def sounds(said: str, line: str) -> bool:
    """Whether a reply said a line: most of its longer words, in any order,
    run together so "Mitra Labs" heard as "MitraLabs" still counts. Only to
    check she said what she was told to, word for word."""
    return overlap(said, line) >= 0.6


def overlap(said: str, line: str) -> float:
    """How much of a line's longer words a reply said, 0 to 1 (`sounds`)."""
    heard = re.sub(r"[^a-z0-9]", "", said.lower())
    wanted = [word for word in re.sub(r"[^a-z0-9 ]", " ", line.lower()).split() if len(word) > 3]
    if not wanted:
        return 1.0
    return sum(word in heard for word in wanted) / len(wanted)


# Words that make a turn a question or a request, not an answer: a reply to it
# is hers to give. Checked at the start of the turn, and "?" anywhere.
_ASKING = re.compile(
    r"^\s*(what|how|why|when|where|which|who|whom|whose|is|are|am|was|were|do|does|did|can|"
    r"could|would|will|should|shall|may|sorry|pardon|excuse me|come again)\b"
    r"|\b(repeat|say (that|it) again|once more|didn'?t (get|catch|hear)|did not (get|catch|"
    r"hear)|not clear|what do you mean|rephrase)\b",
    re.IGNORECASE,
)
# "I don't know" and its kin: an answer, however short (2026-10-02).
_NO_ANSWER = re.compile(
    r"\b(don'?t|do not|can'?t|cannot|couldn'?t) (really )?(know|remember|recall|say)\b"
    r"|\bnot sure\b|\bno idea\b|\bhaven'?t (done|worked|used)\b|\bnever (done|worked|used)\b"
    r"|\b(rather|prefer) not\b|\bskip\b|\bpass\b|\bnext question\b",
    re.IGNORECASE,
)


# A turn that asks to hear the question again, and nothing more: "Sorry?",
# "Pardon?", "Can you repeat that?" (2026-10-03, a "sorry" moved the call on).
_REPEAT = re.compile(
    r"^\W*(sorry|pardon|excuse me|come again|what|huh|hmm)\W*(\b(sorry|pardon|what)\W*)*$"
    r"|\b(repeat|say (that|it) again|once more|didn'?t (get|catch|hear)|did not (get|catch|hear)|"
    r"not clear|what do you mean|rephrase|couldn'?t hear|can'?t hear)\b",
    re.IGNORECASE,
)


def wants_repeat(said: str) -> bool:
    """Whether the candidate's turn asks for the question again instead of
    answering it."""
    return bool(_REPEAT.search(said))


def answered(lines: list[str]) -> bool:
    """Whether what the candidate said under a question holds an answer: any
    turn with words in it that is not a request to hear it again. "I don't
    know" is an answer; "Sorry?" is not. Short is fine: "Immediate" answers
    the notice question."""
    return any(line.strip() and not wants_repeat(line) for line in lines)


def asks(said: str) -> bool:
    """Whether the candidate's turn is a question or a request of theirs."""
    return "?" in said or bool(_ASKING.search(said))


def declined(said: str) -> bool:
    """Whether the candidate's turn says they cannot or will not answer: the
    one kind of answer that is definitely finished, so a reply of hers is
    overruled and the call moves on (2026-10-02: "I don't remember" got
    "that's fine, let's move on" before the next question). Anything else may
    be an answer still coming, a pause mid-thought committed as a turn: judged
    too often as finished by word count (2026-10-02, questions skipped while
    the candidate was mid-answer), so her reply stands and she decides."""
    if not said.strip() or asks(said):
        return False
    return bool(_NO_ANSWER.search(said))


# Fewer words than this, and not a "don't know": maybe a sound or a word she
# could not make out, which the silence check-in is for.
_ANSWER_WORDS = 4


def answerish(said: str) -> bool:
    """Whether the candidate's turn reads like an answer at all, not a
    question or a noise. Never enough by itself to move the call on (that is
    `declined`, or her own call): it is read **after a wait and a silence**,
    where it means the answer she waited on was in fact finished (eval
    2026-10-02: a wait on a finished answer looped "can you hear me" and the
    question four times)."""
    if not said.strip() or asks(said):
        return False
    return bool(_NO_ANSWER.search(said)) or len(said.split()) >= _ANSWER_WORDS
