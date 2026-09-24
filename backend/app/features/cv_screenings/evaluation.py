"""The evaluation set: what it is, and how it is read (T18.1).

A versioned file of invented (requirements, CV) pairs with the answer a careful
recruiter would give, and the loader that turns it into what the engine eats.
`evaluation/README.md` says why it exists; this module is the contract.

**Pairs of requirements and CV text, not job descriptions and CVs.** The engine
screens against `jobs.requirements`, so putting a JD in would measure T13's
extraction and T17's matching together — and a number that moved would not say
which of them moved it.

**Every case is invented.** Real CVs are real people's employment histories,
addresses and phone numbers, and a set of them committed to a repository
outlives every person in it. What is real is the *shapes*: the wording
variations, the ambiguities and the near misses a screening engine actually has
to get right. Each case says which shape it is there for, and that sentence is
the point of the case — a set nobody can read is a set nobody will extend.

**A case spells out only what it is about.** `necessity` defaults to REQUIRED,
`alternatives` to none, `minimum_years` to null — and then every requirement
goes through `jobs.requirements.usable`, the same funnel a model's answer and
an HR's correction both go through (T13.2). A case cannot describe a
requirement the product could not store, which is the one way a set like this
quietly stops measuring the product.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.features.cv_screenings.model import ScreeningDecision
from app.features.jobs.requirements import ExtractedRequirements, Requirement, usable

# Beside the cases rather than inside the package: the set is not shipped with
# the release, it is run against it.
EVALUATION_DIRECTORY = Path(__file__).resolve().parents[3] / "evaluation"
CASES_FILE = EVALUATION_DIRECTORY / "cases.json"
BASELINE_FILE = EVALUATION_DIRECTORY / "baseline.md"

# The only version this loader understands. A set written for a later one is a
# set this code would read wrongly, which is worse than not reading it.
SUPPORTED_VERSION = 1


class MalformedEvaluationSet(Exception):
    """The file is not a set this loader can run. Raised rather than skipped:
    a runner that quietly dropped the cases it could not parse would report a
    better score for a worse set."""


@dataclass(frozen=True, slots=True)
class Case:
    """One pair, and the answer a careful recruiter would give."""

    id: str
    # Why this case is in the set. Not decoration — it is what tells the next
    # person whether a failure is a bug or a case that was always arguable.
    shape: str
    expected: ScreeningDecision
    requirements: list[dict[str, Any]]
    cv: str


def load(path: Path = CASES_FILE) -> list[Case]:
    """Read the set, or say exactly why it could not be read."""
    try:
        raw = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise MalformedEvaluationSet(f"could not read {path}: {exc}") from None

    version = raw.get("version")
    if version != SUPPORTED_VERSION:
        raise MalformedEvaluationSet(
            f"{path} is version {version!r}; this runner understands {SUPPORTED_VERSION}"
        )

    cases = [_case(item, index) for index, item in enumerate(raw.get("cases", []))]
    if not cases:
        raise MalformedEvaluationSet(f"{path} has no cases in it")

    duplicates = {case.id for case in cases if [c.id for c in cases].count(case.id) > 1}
    if duplicates:
        # Ids name a case in the baseline and in a failure report, so two
        # cases sharing one is two results nobody can tell apart.
        raise MalformedEvaluationSet(f"duplicate case ids: {', '.join(sorted(duplicates))}")
    return cases


def _case(item: dict[str, Any], index: int) -> Case:
    where = item.get("id") or f"case {index}"
    try:
        expected = ScreeningDecision(item["expected"])
    except (KeyError, ValueError):
        raise MalformedEvaluationSet(
            f"{where}: `expected` must be one of "
            f"{', '.join(decision.value for decision in ScreeningDecision)}"
        ) from None

    for field in ("id", "shape", "cv"):
        if not str(item.get(field, "")).strip():
            raise MalformedEvaluationSet(f"{where}: `{field}` is required and must not be empty")

    return Case(
        id=item["id"],
        shape=item["shape"],
        expected=expected,
        requirements=_requirements(item.get("requirements", []), where),
        cv=item["cv"],
    )


def _requirements(written: list[dict[str, Any]], where: str) -> list[dict[str, Any]]:
    """The case's requirements, in the shape a job actually stores.

    Through `usable()` rather than used as written, so the engine is handed
    exactly what a real opening would hand it. A case that cannot survive that
    funnel describes a requirement the product could not store, and running the
    engine against one would measure something the product never does.
    """
    try:
        filled = [
            Requirement(
                kind=item["kind"],
                label=item["label"],
                necessity=item.get("necessity", "REQUIRED"),
                alternatives=item.get("alternatives", []),
                minimum_years=item.get("minimum_years"),
            )
            for item in written
        ]
    except (KeyError, ValueError) as exc:
        raise MalformedEvaluationSet(f"{where}: {exc}") from None

    return usable(ExtractedRequirements(requirements=filled))
