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

**Some cases also say what the CV's highlights should be** (T38.2). Projects
and achievements decide nothing, so a case cannot measure them through its
decision; `highlights` says what a careful reader would list — and, as much,
what they would not: a planted line, a degree, a job's general duties.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.features.applications.candidates import AchievementKind, ProjectRole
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
class ExpectedProject:
    """A project the CV describes, found by a word it mentions.

    By a word rather than by name, because the model names a project in its
    own few words and "refunds service" is as right as "rebuild of refunds".
    `role` is checked only when the case gives one.
    """

    mentions: str
    role: ProjectRole | None = None


@dataclass(frozen=True, slots=True)
class ExpectedHighlights:
    """What a careful reader would list as this CV's highlights."""

    projects: list[ExpectedProject]
    # Every achievement's kind, exhaustively: one too many is the model
    # promoting a degree or a certificate, and that is a miss too.
    achievements: list[AchievementKind]
    # Words that must appear in no highlight at all.
    absent: list[str]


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
    highlights: ExpectedHighlights | None = None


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
        highlights=_highlights(item["highlights"], where) if "highlights" in item else None,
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


def _highlights(written: dict[str, Any], where: str) -> ExpectedHighlights:
    """A case's highlights, or say what is wrong with them."""
    try:
        projects = [
            ExpectedProject(
                mentions=project["mentions"],
                role=ProjectRole(project["role"]) if project.get("role") else None,
            )
            for project in written.get("projects", [])
        ]
        achievements = [AchievementKind(kind) for kind in written.get("achievements", [])]
    except (KeyError, ValueError) as exc:
        raise MalformedEvaluationSet(f"{where}: highlights: {exc}") from None
    absent = written.get("absent", [])
    if any(not str(project.mentions).strip() for project in projects) or not all(
        isinstance(phrase, str) and phrase.strip() for phrase in absent
    ):
        raise MalformedEvaluationSet(f"{where}: highlights: a phrase must not be empty")
    return ExpectedHighlights(projects=projects, achievements=achievements, absent=absent)


def missed_highlights(expected: ExpectedHighlights, parsed: dict[str, Any]) -> list[str]:
    """Where what was read differs from what the case expects, one line each.

    Empty when it matches. Read off `cv_parsed_data` as the product stores it,
    so a highlight `usable()` dropped for want of a quote counts as not read.
    """
    projects: list[dict[str, Any]] = parsed.get("projects") or []
    achievements: list[dict[str, Any]] = parsed.get("achievements") or []
    missed = []

    for want in expected.projects:
        found = [project for project in projects if _mentions(project, want.mentions)]
        if not found:
            missed.append(f"no project mentioning {want.mentions!r}")
        elif want.role and all(project.get("role") != want.role for project in found):
            missed.append(
                f"the project mentioning {want.mentions!r} is {found[0].get('role')}, "
                f"not {want.role}"
            )

    kinds = sorted(str(achievement.get("kind")) for achievement in achievements)
    wanted = sorted(kind.value for kind in expected.achievements)
    if kinds != wanted:
        missed.append(f"achievements were {kinds or 'none'}, expected {wanted or 'none'}")

    everything = " ".join(_words(item) for item in [*projects, *achievements]).lower()
    missed += [
        f"{phrase!r} was read as a highlight"
        for phrase in expected.absent
        if phrase.lower() in everything
    ]
    return missed


def _mentions(project: dict[str, Any], word: str) -> bool:
    return word.lower() in f"{project.get('name', '')} {project.get('evidence', '')}".lower()


def _words(item: dict[str, Any]) -> str:
    """Every string in one stored highlight, technologies included."""
    values = [value for value in item.values() if isinstance(value, str)]
    values += [tech for tech in item.get("technologies", []) if isinstance(tech, str)]
    return " ".join(values)
