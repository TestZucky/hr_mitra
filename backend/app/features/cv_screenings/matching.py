"""What the rules could not settle, asked of a model (T17.2).

The rule layer (T17.1) is strict on purpose: it confirms what a CV plainly
says and answers `UNKNOWN` to everything else, because a near miss becoming a
confident verdict is how a machine rejects somebody for their choice of words.
This is where those near misses go — "Postgres" against PostgreSQL, "REST
services" against REST APIs, a CV that describes running Kubernetes without
naming it.

**Only the unresolved ones are asked about.** What the rules settled is
settled; sending it again would pay for a second opinion on a question that has
a deterministic answer, and invite a model to disagree with arithmetic.

**Evidence or it did not happen.** A `MATCHED` without a quote is downgraded to
`UNCERTAIN` here, in code — not left to the prompt, which asks for the same
thing and is a request rather than a guarantee. It is the same rule T16.1
applies to a parsed field, and it is what makes an answer checkable: the HR
sees the line from the CV, not the model's word for it.

**There is no decision in this schema either** (T16.2). The model answers about
requirements, one at a time; whether the candidate passes is code's (T17.3).
Giving it somewhere to put a verdict would hand back the defence the last story
established, and the whole point of three layers is that the third one is the
one that decides.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.core.llm import LlmClient, LlmError, load_prompt

logger = logging.getLogger(__name__)

PROMPT_NAME = "match_requirements"
PROMPT_VERSION = "v3"

# What the rendered prompt puts the numbered requirements in place of. **The CV
# is not in the prompt at all** — it goes as `data` (T16.2).
REQUIREMENTS_PLACEHOLDER = "{{requirements}}"
# Today's date, for a role that runs to "present" (v3). Without it the model
# has no end to measure a current job to, and hedged on CVs whose dates plainly
# added up (T38.2's unsteady case). Prompts before v3 have no such placeholder.
TODAY_PLACEHOLDER = "{{today}}"

# An evidence quote is a line or two of a CV, not a page of it. Matches what
# T16.1 keeps for a parsed field, so the two read alike on the screen.
MAX_EVIDENCE_LENGTH = 500

MATCHING_FAILED = "screening.matching_failed"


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


class Matches(BaseModel):
    """The whole answer. A wrapper, because the schema a model is constrained
    to has to be an object rather than a bare list."""

    matches: list[Match]


@dataclass(frozen=True, slots=True)
class Resolved:
    """One requirement the rules could not settle, and what the model made of it."""

    requirement: dict[str, Any]
    verdict: MatchVerdict
    # The quote behind a `MATCHED`. `None` for the other two, which is what
    # makes them the other two.
    evidence: str | None = None


def render(
    prompt_text: str, requirements: list[dict[str, Any]], *, today: date | None = None
) -> str:
    """Put the numbered requirements into the prompt.

    Numbered because the answer comes back by index. Pairing on the label
    instead would mean trusting the model to echo a string exactly, and an
    answer about "Python 3" when the requirement said "Python" would either be
    dropped or matched to the wrong row — silently, and in the HR's favour or
    the candidate's depending on the day.

    **The requirements go in the prompt and the CV does not.** They are the
    question being asked, and they came from the signed-in customer's own job
    description rather than from a stranger — the same asymmetry T16.2 recorded
    for the JD extractor, and the same place to revisit it.
    """
    lines = [f"{index}. {_describe(item)}" for index, item in enumerate(requirements)]
    on = (today or datetime.now(UTC).date()).isoformat()
    return prompt_text.replace(REQUIREMENTS_PLACEHOLDER, "\n".join(lines)).replace(
        TODAY_PLACEHOLDER, on
    )


def _describe(requirement: dict[str, Any]) -> str:
    """One requirement as a line the model reads.

    **`kind` is included and `necessity` is not**, and the difference is the
    point. `kind` says what is being asked — a certificate somebody holds is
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


async def resolve(
    llm: LlmClient, *, requirements: list[dict[str, Any]], cv_text: str
) -> tuple[list[Resolved], str | None, str | None]:
    """Ask the model about the requirements the rules could not settle.

    Answers `(resolved, model_name, prompt_version)` — the last two for the
    `cv_screenings` row, because a decision nobody can attribute to a prompt is
    a decision nobody can improve on (T12).

    **Nothing to ask means nothing is asked.** An opening whose requirements the
    rules settled entirely costs no model call at all, which is the ordinary
    case for a tidy CV and an opening that asks for named skills.

    **A model that cannot answer leaves everything `UNCERTAIN`**, rather than
    raising. That is not a failure of the screening: uncertainty is a state
    this product has a decision for, and T17.3 turns it into REVIEW — a person
    looks, which is exactly what should happen when the machine could not.
    """
    if not requirements:
        return [], None, None

    prompt = load_prompt(PROMPT_NAME, PROMPT_VERSION)
    try:
        completion = await llm.complete(
            prompt=render(prompt.text, requirements),
            # The CV as its own message, never spliced into the prompt (T16.2).
            data=cv_text,
            prompt_version=prompt.version,
            expecting=Matches,
        )
    except LlmError as exc:
        # The type and nothing else: the message can quote the CV back.
        logger.warning(
            "could not match a CV against the requirements",
            extra={"event": MATCHING_FAILED, "cause": type(exc).__name__},
        )
        return [_unresolved(item) for item in requirements], None, None

    answers = {match.index: match for match in completion.content.matches}
    return (
        [_resolved(item, answers.get(index)) for index, item in enumerate(requirements)],
        completion.model_name,
        completion.prompt_version,
    )


def _resolved(requirement: dict[str, Any], match: Match | None) -> Resolved:
    """One answer, held to the rule the prompt only asks for.

    An item the model skipped is `UNCERTAIN` rather than missing: it did not
    say the CV lacks this, it said nothing at all, and those reach the HR as
    different sentences.
    """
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
