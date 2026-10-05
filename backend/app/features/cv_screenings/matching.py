"""What the rules could not settle, answered by the model (T17.2).

The rule layer (T17.1) is strict on purpose: it confirms what a CV plainly
says and answers `UNKNOWN` to everything else, because a near miss becoming a
confident verdict is how a machine rejects somebody for their choice of words.
The model's answers are where those near misses go, "Postgres" against
PostgreSQL, "REST services" against REST APIs, a CV that describes running
Kubernetes without naming it.

**Asked in the same call that reads the CV** (`applications.candidates.read`).
The requirements are numbered here, for every opening the CV might be screened
against, and the answers come back by number and are split out again here. The
model answers about every requirement, because the rules run on facts that the
same call returns, but **what the rules settle stays settled** (`policy.combine`):
an answer is only used where the rules said `UNKNOWN`.

**Evidence or it did not happen.** A `MATCHED` without a quote is downgraded to
`UNCERTAIN` here, in code, not left to the prompt, which asks for the same
thing and is a request rather than a guarantee. It is the same rule T16.1
applies to a parsed field, and it is what makes an answer checkable: the HR
sees the line from the CV, not the model's word for it.

**There is no decision in this schema either** (T16.2). The model answers about
requirements, one at a time; whether the candidate passes is code's (T17.3).
Giving it somewhere to put a verdict would hand back the defence the last story
established, and the whole point of three layers is that the third one is the
one that decides.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

# What the rendered prompt puts the numbered requirements in place of. **The CV
# is not in the prompt at all**, it goes as `data` (T16.2).
REQUIREMENTS_PLACEHOLDER = "{{requirements}}"
# Today's date, for a role that runs to "present". Without it the model has no
# end to measure a current job to, and hedged on CVs whose dates plainly added
# up (T38.2's unsteady case).
TODAY_PLACEHOLDER = "{{today}}"
# What the numbered openings go in place of, for the model to say which of
# them is the candidate's line of work. Only for a CV sent without an opening.
OPENINGS_PLACEHOLDER = "{{openings}}"

# What the model is told when there is nothing to judge, a CV uploaded without
# an opening while none is recruiting. It still reads the candidate.
NO_REQUIREMENTS = "There are none. Answer with an empty `matches` list."
# What it is told when no opening is being chosen: a CV sent to one is judged
# there, whatever its line of work.
NO_OPENINGS = "There are none. Answer with an empty `roles` list."

# An evidence quote is a line or two of a CV, not a page of it. Matches what
# T16.1 keeps for a parsed field, so the two read alike on the screen.
MAX_EVIDENCE_LENGTH = 500


class MatchVerdict(StrEnum):
    """What the model made of one requirement.

    Named for the three lists a screening stores (T10.2): `matched_requirements`,
    `missing_requirements`, `uncertain_requirements`. One vocabulary from the
    prompt to the column to the card.
    """

    MATCHED = "MATCHED"
    MISSING = "MISSING"
    UNCERTAIN = "UNCERTAIN"


class Match(BaseModel):
    """The model's answer about one requirement."""

    index: int = Field(description="Which requirement this is about, from the numbered list.")
    verdict: MatchVerdict
    evidence: str = Field(description="The words from the CV that show it. Empty unless MATCHED.")


class RoleFit(BaseModel):
    """The model's answer about one opening: is it the candidate's line of
    work (2026-10-05)."""

    opening: int = Field(description="Which opening this is about, from the numbered list.")
    fits: bool
    evidence: str = Field(description="The words from the CV that show it. Empty unless fits.")


@dataclass(frozen=True, slots=True)
class Resolved:
    """One requirement the rules could not settle, and what the model made of it."""

    requirement: dict[str, Any]
    verdict: MatchVerdict
    # The quote behind a `MATCHED`. `None` for the other two, which is what
    # makes them the other two.
    evidence: str | None = None


@dataclass(frozen=True, slots=True)
class Opening:
    """One opening a CV is judged against: its title, for the model to read the
    requirements in context, and the requirements as `jobs.requirements` stores
    them."""

    title: str
    requirements: list[dict[str, Any]]


def render(
    prompt_text: str,
    openings: Sequence[Opening],
    *,
    placing: bool = False,
    today: date | None = None,
) -> str:
    """Put the numbered requirements, today's date and, when `placing` a CV
    sent without an opening, the numbered openings into the prompt.

    **Numbered across every opening**, one run of numbers, because the answer
    comes back by number. Pairing on the label instead would mean trusting the
    model to echo a string exactly, and an answer about "Python 3" when the
    requirement said "Python" would either be dropped or matched to the wrong
    row, silently, and in the HR's favour or the candidate's depending on the
    day. `answered` below undoes the numbering.

    **The requirements go in the prompt and the CV does not.** They are the
    question being asked, and they came from the signed-in customer's own job
    description rather than from a stranger, the same asymmetry T16.2 recorded
    for the JD extractor, and the same place to revisit it.
    """
    lines: list[str] = []
    number = 0
    for opening in openings:
        if not opening.requirements:
            continue
        lines.append(f"Opening: {opening.title}")
        for item in opening.requirements:
            lines.append(f"{number}. {_describe(item)}")
            number += 1
        lines.append("")
    listed = "\n".join(lines).strip() or NO_REQUIREMENTS
    titles = "\n".join(f"{number}. {opening.title}" for number, opening in enumerate(openings))
    on = (today or datetime.now(UTC).date()).isoformat()
    return (
        prompt_text.replace(REQUIREMENTS_PLACEHOLDER, listed)
        .replace(OPENINGS_PLACEHOLDER, titles if placing and titles else NO_OPENINGS)
        .replace(TODAY_PLACEHOLDER, on)
    )


def _describe(requirement: dict[str, Any]) -> str:
    """One requirement as a line the model reads.

    **`kind` is included and `necessity` is not**, and the difference is the
    point. `kind` says what is being asked, a certificate somebody holds is
    not a skill they can demonstrate, and T18a.2 exists because the model was
    reading six years of AWS work as an AWS certification on a CV that said
    "no formal certifications". `necessity` says how much the answer matters,
    and telling the model which items are the important ones is an invitation
    to try harder on those: a thumb on the scale rather than better matching.
    """
    kind = str(requirement.get("kind", "")).strip()
    label = str(requirement.get("label", "")).strip()
    alternatives = [str(one) for one in requirement.get("alternatives") or [] if str(one).strip()]
    described = f"{label} (any one of: {', '.join(alternatives)})" if alternatives else label
    return f"[{kind}] {described}" if kind else described


def answered(openings: Sequence[Opening], matches: Sequence[Match]) -> list[list[Resolved]]:
    """The model's answers, split back out per opening in `render`'s numbering.

    One list per opening, aligned with its requirements, so `policy.combine`
    can pair each requirement with the answer about it. An item the model
    skipped is `UNCERTAIN` rather than missing: it did not say the CV lacks
    this, it said nothing at all, and those reach the HR as different
    sentences.
    """
    by_number = {match.index: match for match in matches}
    split: list[list[Resolved]] = []
    number = 0
    for opening in openings:
        answers = []
        for item in opening.requirements:
            answers.append(_resolved(item, by_number.get(number)))
            number += 1
        split.append(answers)
    return split


def role_fits(openings: Sequence[Opening], roles: Sequence[RoleFit]) -> list[bool]:
    """Which openings are the candidate's line of work, one per opening in
    `render`'s numbering. **A fit needs a quote**, held here as `_resolved`
    holds a match, and an opening the model skipped is not a fit: a CV is
    only placed where the model said, and showed, that it belongs."""
    fitting = {role.opening for role in roles if role.fits and role.evidence.strip()}
    return [number in fitting for number in range(len(openings))]


def unanswered(requirements: list[dict[str, Any]]) -> list[Resolved]:
    """Every requirement `UNCERTAIN`, what a CV the model could not read is
    judged with. Not a failure of the screening: uncertainty is a state this
    product has a decision for, and T17.3 turns it into REVIEW."""
    return [_unresolved(item) for item in requirements]


def _resolved(requirement: dict[str, Any], match: Match | None) -> Resolved:
    """One answer, held to the rule the prompt only asks for."""
    if match is None:
        return _unresolved(requirement)

    evidence = match.evidence.strip()[:MAX_EVIDENCE_LENGTH]
    if match.verdict == MatchVerdict.MATCHED and not evidence:
        # **Enforced here, not trusted from the prompt.** A match nobody can
        # check is worse than no match, and this is the difference between the
        # rule being a request and the rule being true.
        return _unresolved(requirement)
    if match.verdict != MatchVerdict.MATCHED:
        # A quote alongside "missing" is the model showing its working for an
        # absence, which is not evidence of anything and would read on the card
        # as though it were.
        return Resolved(requirement, match.verdict)
    return Resolved(requirement, MatchVerdict.MATCHED, evidence)


def _unresolved(requirement: dict[str, Any]) -> Resolved:
    return Resolved(requirement, MatchVerdict.UNCERTAIN)
