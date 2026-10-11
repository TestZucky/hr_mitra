"""The CV score out of 100, part by part (2026-10-02).

Seven parts, weighted in `app/core/scoring.py`: must-have skills, relevant
experience, role match, nice-to-have skills, domain, education and
certifications, achievements and projects. **The model judges items and code
adds them up**: every item is MATCHED with a quote from the CV, UNCERTAIN or
MISSING, as a requirement is, and each part's points are its weight times the
share of its items found, an unclear one earning half.

The opening's requirements give four of the parts (skills by necessity,
experience, certifications). The other three come from its role profile
(`jobs.profile`): each responsibility, the domain, the education and one
achievements item are asked about **as extra numbered items in the same read
of the CV** (`scoring_items`), so there is no second call and no second way
of judging. These items only score: they never decide PASS or REJECT.

Location is not scored: it is a flag for the HR, with experience past the top
of the range, and a CV from another country than the opening's. A part the
opening does not ask about gives its points to the rest in proportion.
"""

from dataclasses import dataclass
from typing import Any

from app.core import scoring
from app.core.countries import name_of
from app.core.world import WORLD
from app.features.cv_screenings.matching import MatchVerdict

# The kinds that only score, beside the four a requirement can be.
RESPONSIBILITY = "RESPONSIBILITY"
DOMAIN = "DOMAIN"
EDUCATION = "EDUCATION"
ACHIEVEMENT = "ACHIEVEMENT"
SCORED_ONLY = frozenset({RESPONSIBILITY, DOMAIN, EDUCATION, ACHIEVEMENT})

_ACHIEVEMENTS = "Concrete results or projects relevant to this role"


def scoring_items(profile: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The items the role profile adds to an opening's numbered list, for the
    model to judge with the requirements. None for an opening read before
    the profile existed: its score is the requirements' parts alone."""
    if not profile:
        return []

    def item(kind: str, label: str) -> dict[str, Any]:
        return {
            "kind": kind,
            "label": label,
            "necessity": "PREFERRED",
            "alternatives": [],
            "minimum_years": None,
        }

    items = [item(RESPONSIBILITY, duty) for duty in profile.get("responsibilities") or []]
    if profile.get("domain"):
        items.append(item(DOMAIN, profile["domain"]))
    if profile.get("education"):
        items.append(item(EDUCATION, profile["education"]))
    items.append(item(ACHIEVEMENT, _ACHIEVEMENTS))
    return items


@dataclass(frozen=True, slots=True)
class Place:
    """Where an opening is, for the flag on a CV from elsewhere (2026-10-11):
    its country's ISO code, whether it is remote, and its work-rights boxes."""

    country: str
    remote: bool = False
    needs_work_rights: bool = False
    sponsors_visa: bool = False


@dataclass(frozen=True, slots=True)
class Judged:
    """One item and what was made of it: a requirement's outcome, or a
    scoring item's."""

    requirement: dict[str, Any]
    verdict: MatchVerdict
    evidence: str | None


def _part(item: Judged) -> str | None:
    kind = item.requirement.get("kind")
    required = item.requirement.get("necessity", "REQUIRED") == "REQUIRED"
    return {
        "SKILL": "must_have_skills" if required else "nice_to_have_skills",
        "EXPERIENCE": "relevant_experience",
        "CERTIFICATION": "education_certifications",
        EDUCATION: "education_certifications",
        RESPONSIBILITY: "role_match",
        DOMAIN: "domain",
        ACHIEVEMENT: "achievements_projects",
    }.get(str(kind))


def _credit(item: Judged, years: float | None) -> float:
    """What one item earns, 0 to 1. Experience short of its minimum earns its
    share of the years, not nothing: 3 of 4 years is three quarters."""
    if item.verdict is MatchVerdict.MISSING and item.requirement.get("kind") == "EXPERIENCE":
        minimum = item.requirement.get("minimum_years")
        if years is not None and minimum:
            return max(0.0, min(1.0, years / float(minimum)))
    return scoring.CREDIT[item.verdict.value]


def _shares(present: list[str]) -> dict[str, int]:
    """Each present part's points out of 100, whole numbers that add up to
    exactly 100: its weight re-spread over the parts present, the remainders
    going to the largest fractions."""
    total = sum(scoring.CV_WEIGHTS[part] for part in present)
    exact = {part: scoring.CV_WEIGHTS[part] * 100 / total for part in present}
    shares = {part: int(value) for part, value in exact.items()}
    left = 100 - sum(shares.values())
    for part in sorted(present, key=lambda p: exact[p] - shares[p], reverse=True)[:left]:
        shares[part] += 1
    return shares


def breakdown(
    judged: list[Judged],
    parsed: dict[str, Any] | None,
    profile: dict[str, Any] | None,
    place: Place | None = None,
) -> dict[str, Any] | None:
    """The score, its parts, and the flags beside it, as saved on the
    screening. None when nothing could be scored: an opening that asks for
    nothing, where a score would be a number about nothing."""
    years = ((parsed or {}).get("total_experience") or {}).get("years")
    by_part: dict[str, list[Judged]] = {}
    for item in judged:
        part = _part(item)
        if part is not None:
            by_part.setdefault(part, []).append(item)
    present = [part for part in scoring.CV_WEIGHTS if by_part.get(part)]
    if not present:
        return None

    shares = _shares(present)
    parts: dict[str, Any] = {}
    for part in scoring.CV_WEIGHTS:
        items = by_part.get(part, [])
        if not items:
            parts[part] = {"weight": 0, "points": 0, "items": []}
            continue
        found = sum(_credit(item, years) for item in items) / len(items)
        parts[part] = {
            "weight": shares[part],
            "points": round(shares[part] * found),
            "items": [
                {
                    "label": str(item.requirement.get("label", "")),
                    "verdict": item.verdict.value,
                    "evidence": item.evidence,
                }
                for item in items
            ],
        }
    must = parts["must_have_skills"]
    return {
        "rubric": scoring.CV_RUBRIC,
        "total": sum(part["points"] for part in parts.values()),
        # The share of the must-have points earned, for the gate
        # (`scoring.MUST_HAVE_GATE`); None for an opening with no must-haves.
        "must_have_percent": round(100 * must["points"] / must["weight"])
        if must["weight"]
        else None,
        "parts": parts,
        "flags": _flags(judged, years, profile, _abroad(parsed, place)),
    }


# Country names said with "the": "in the United States", "the Netherlands".
_WITH_THE = ("United ", "Netherlands", "Philippines", "Bahamas", "Gambia", "Maldives")


def the(name: str) -> str:
    """A country's name as a sentence says it: "the United States", "India"."""
    with_the = name.startswith(_WITH_THE) or name.endswith(" Republic")
    return f"the {name}" if with_the else name


def _abroad(parsed: dict[str, Any] | None, place: Place | None) -> str | None:
    """The flag for a CV from another country than the opening's, or None.
    Never a verdict: the CV may be out of date, or the candidate moving back.
    A remote role with no work-rights box does not mind where they are."""
    country = ((parsed or {}).get("country") or {}).get("value")
    if place is None or country not in WORLD or country == place.country:
        return None
    shows = f"Country: the CV shows {the(WORLD[country])}"
    there = the(name_of(place.country))
    if place.needs_work_rights and not place.sponsors_visa:
        return f"{shows}, and this role needs the right to work in {there}."
    if place.needs_work_rights:
        return f"{shows}. This role is in {there}, and you sponsor a visa."
    if place.remote:
        return None
    return f"{shows}, and this role is in {there}."


def _flags(
    judged: list[Judged],
    years: float | None,
    profile: dict[str, Any] | None,
    abroad: str | None = None,
) -> list[str]:
    """What the HR should see beside the score, never in it."""
    flags = [
        f"Location: the CV does not show {item.requirement.get('label')}."
        for item in judged
        if item.requirement.get("kind") == "LOCATION" and item.verdict is not MatchVerdict.MATCHED
    ]
    top = (profile or {}).get("experience_max_years")
    if years is not None and top is not None and years > top:
        flags.append(f"Experience: {years:g} years, above the {top:g}-year top of the range.")
    if abroad:
        flags.append(abroad)
    return flags
