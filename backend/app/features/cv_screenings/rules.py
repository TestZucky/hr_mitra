"""What can be decided about a CV without asking a model (T17.1).

Pure functions over two pieces of plain data: the requirements an opening asks
for (`jobs.requirements`, T13) and what was read off the CV
(`applications.cv_parsed_data`, T16.1). No database, no model, no clock — so
every answer here is reproducible from its inputs, which is the whole reason
this layer exists in front of the other two.

**Three answers, and the third is the important one.** `MET`, `NOT_MET` and
`UNKNOWN` — never a guess. A rule that cannot settle something says so and
hands it on: T17.2 asks the model about wording and equivalents, and T17.3
turns what is left into a decision. A layer that collapsed "I cannot tell" into
"not met" would reject people for having written their CV differently.

**Only one thing here can say NOT_MET, and it needs a number to do it.**
Experience is the single requirement a rule can fail honestly: the opening asks
for four years, the CV says two, and no amount of rewording changes that. Every
other check answers `MET` or `UNKNOWN`, because the alternative is a machine
deciding that "Bengaluru" is not "Pune" for somebody who wrote "open to
relocation" three lines further down. That asymmetry is deliberate and it is
what the whole product's promise rests on: **never reject confidently on thin
evidence.**

**And experience can *only* say NOT_MET** (T18a.3). The total on the row is an
upper bound rather than a measurement of the right thing: below the minimum is
sound, because nobody with two years in total has four years of anything, but
at or above it says nothing about having worked that long at the kind of thing
the requirement names. That question goes to the model.

Matching is strict on purpose. A near miss becomes `UNKNOWN` and costs one
model call; a loose match becomes a `MET` nobody checked. So "Java" does not
match "JavaScript", and "REST API" does not match "REST APIs" — the second is
T17.2's to resolve, and it has the CV in front of it.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, TypeGuard

# A requirement's `kind`, as `jobs.requirements` stores it (T13.1).
SKILL = "SKILL"
EXPERIENCE = "EXPERIENCE"
LOCATION = "LOCATION"
CERTIFICATION = "CERTIFICATION"

# Everything that is not a letter or a digit, for normalising two spellings of
# one thing into one string: "REST-APIs" and "rest apis" both become "rest apis".
_NOT_WORD = re.compile(r"[^0-9a-z]+")


class Verdict(StrEnum):
    """What a rule concluded about one requirement.

    `UNKNOWN` is not a failure to run — it is the honest answer when the CV
    does not settle the question, and it is what sends an item to the model
    (T17.2) rather than to the HR as a shortfall.
    """

    MET = "MET"
    NOT_MET = "NOT_MET"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class Checked:
    """One requirement, and what the rules made of it."""

    requirement: dict[str, Any]
    verdict: Verdict
    # The words from the CV behind a `MET`, or behind the one `NOT_MET` there
    # can be. `None` for `UNKNOWN`: there is nothing to point at, which is
    # exactly what makes it unknown.
    evidence: str | None = None

    @property
    def label(self) -> str:
        label = self.requirement.get("label")
        return label if isinstance(label, str) else ""


def check_all(requirements: list[dict[str, Any]], parsed: dict[str, Any] | None) -> list[Checked]:
    """Run every rule that applies, in the order the opening lists them.

    A CV nothing could be parsed out of answers `UNKNOWN` to everything rather
    than `NOT_MET` to everything — the difference between a candidate nobody
    could read and a candidate who does not qualify.
    """
    data = parsed or {}
    return [_check(requirement, data) for requirement in requirements]


def _check(requirement: dict[str, Any], parsed: dict[str, Any]) -> Checked:
    kind = requirement.get("kind")
    if kind == EXPERIENCE:
        return _check_experience(requirement, parsed)
    if kind == LOCATION:
        return _check_location(requirement, parsed)
    if kind in (SKILL, CERTIFICATION):
        return _check_claimed(requirement, parsed)
    # A kind nothing here knows about is not a kind to invent an answer for.
    return Checked(requirement, Verdict.UNKNOWN)


def _check_experience(requirement: dict[str, Any], parsed: dict[str, Any]) -> Checked:
    """The one rule that may say NOT_MET — and it can only ever say that.

    **The total is an upper bound, not a measurement of the right thing**
    (T18a.3). `total_experience` is one undifferentiated figure (T16.1) and a
    requirement qualifies the kind it wants: "four years of software
    engineering" is not answered by a career changer's eight years, seven of
    which were mechanical. So:

    - Below the minimum is `NOT_MET`, and soundly. Nobody with two years in
      total has four years of anything, whatever kind is being asked for. This
      is the one honest rejection this product makes and it is untouched.
    - At or above the minimum is **`UNKNOWN`, not `MET`**. Having worked long
      enough overall says nothing about having worked long enough at *this*,
      and the model reads the requirement's own wording against the CV (T17.2)
      — which is the only place that judgement can be made.

    **A missing figure is `UNKNOWN`, never a zero.** The CV may not have said,
    or T16.1 may have dropped an answer it judged impossible — a graduation
    year read as a start date. Both mean "cannot tell", and reading either as
    "no experience" would reject a candidate for how their CV was typeset.

    A requirement with no `minimum_years` is `UNKNOWN` too: "solid backend
    experience" is a real thing to ask for and not a thing to measure.
    """
    minimum = requirement.get("minimum_years")
    experience = parsed.get("total_experience")
    if not isinstance(minimum, int | float):
        return Checked(requirement, Verdict.UNKNOWN)
    if not isinstance(experience, dict) or not isinstance(experience.get("years"), int | float):
        return Checked(requirement, Verdict.UNKNOWN)

    if float(experience["years"]) >= float(minimum):
        return Checked(requirement, Verdict.UNKNOWN)

    evidence = experience.get("evidence")
    return Checked(requirement, Verdict.NOT_MET, evidence if isinstance(evidence, str) else None)


def _check_location(requirement: dict[str, Any], parsed: dict[str, Any]) -> Checked:
    """MET when the CV plainly says the right place, `UNKNOWN` otherwise.

    **Never `NOT_MET`.** A CV saying Bengaluru against an opening in Pune is
    not a candidate who fails — it is a candidate who may be relocating, may
    work remotely, or may have written down where they were born. The model
    reads the rest of the CV (T17.2) and the HR reads the answer; a rule that
    rejected here would be the single easiest way for this product to throw
    away good people.
    """
    location = parsed.get("location")
    if not isinstance(location, dict):
        return Checked(requirement, Verdict.UNKNOWN)

    matched = _matches(requirement, str(location.get("value", "")))
    if not matched:
        return Checked(requirement, Verdict.UNKNOWN)
    evidence = location.get("evidence")
    return Checked(requirement, Verdict.MET, evidence if isinstance(evidence, str) else None)


def _check_claimed(requirement: dict[str, Any], parsed: dict[str, Any]) -> Checked:
    """A skill or a certification the CV claims by name.

    Also never `NOT_MET`: a CV that does not name Kubernetes may still describe
    running one, and that is exactly the question T17.2 was added to answer. A
    rule here can only confirm.

    `current_role` counts as well as `skills` — "Senior Python Developer" names
    a skill as surely as a list of them does.
    """
    for claim in _claims(parsed):
        if _matches(requirement, claim["value"]):
            return Checked(requirement, Verdict.MET, claim["evidence"])
    return Checked(requirement, Verdict.UNKNOWN)


def _claims(parsed: dict[str, Any]) -> list[dict[str, str]]:
    """Everything on the row that is a candidate saying what they can do."""
    claims: list[dict[str, str]] = []
    skills = parsed.get("skills")
    if isinstance(skills, list):
        claims.extend(item for item in skills if _is_detail(item))
    role = parsed.get("current_role")
    if _is_detail(role):
        claims.append(role)
    return claims


def _is_detail(value: Any) -> TypeGuard[dict[str, str]]:
    """A `{value, evidence}` pair as T16.1 stores one.

    A `TypeGuard` rather than a plain `bool` so the narrowing survives into the
    caller: `cv_parsed_data` is JSONB and arrives as `Any`, and a check whose
    result the type checker forgets is a check somebody removes later.
    """
    return (
        isinstance(value, dict)
        and isinstance(value.get("value"), str)
        and isinstance(value.get("evidence"), str)
    )


def _matches(requirement: dict[str, Any], claim: str) -> bool:
    """Does `claim` name what this requirement asks for, or one of its alternatives?

    Whole words after normalising, so "FastAPI" matches "FastAPI, Flask" and
    **"Java" does not match "JavaScript"** — the substring version of this
    check is a bug with a name, and it would report a Java requirement as met
    by every frontend CV in the batch.
    """
    wanted = [requirement.get("label"), *(requirement.get("alternatives") or [])]
    normalised_claim = _normalise(claim)
    return any(
        _contains_words(normalised_claim, _normalise(one))
        for one in wanted
        if isinstance(one, str) and _normalise(one)
    )


def _normalise(text: str) -> str:
    """Lowercased, with everything that is not a letter or a digit as a single
    space. Two spellings of one thing become one string; two different things
    do not."""
    return _NOT_WORD.sub(" ", text.lower()).strip()


def _contains_words(haystack: str, needle: str) -> bool:
    """`needle` as a whole run of words inside `haystack`.

    Both are already normalised to space-separated words, so padding each end
    with a space turns "is this a substring?" into "is this a run of whole
    words?" without a regular expression per comparison.
    """
    return f" {needle} " in f" {haystack} "
