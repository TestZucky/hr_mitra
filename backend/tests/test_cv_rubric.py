"""The CV score out of 100, part by part (2026-10-02, `cv_screenings.rubric`).

Worth protecting: the parts add up to the total and the weights to 100; a part
the opening does not ask about gives its points to the rest; experience short
of its minimum earns its share; the role profile's items score but never
decide; location and experience past the range are flags, not points.
"""

from typing import Any

from app.core import scoring
from app.features.cv_screenings import rubric
from app.features.cv_screenings.matching import MatchVerdict, Resolved
from app.features.cv_screenings.model import ScreeningDecision
from app.features.cv_screenings.service import decide_about

M, U, X = MatchVerdict.MATCHED, MatchVerdict.UNCERTAIN, MatchVerdict.MISSING


def item(kind: str, label: str, verdict: MatchVerdict, **extra: Any) -> rubric.Judged:
    requirement = {"kind": kind, "label": label, "necessity": extra.pop("necessity", "REQUIRED")}
    requirement.update(extra)
    return rubric.Judged(requirement, verdict, "a quote" if verdict is M else None)


PROFILE = {
    "responsibilities": ["Build REST APIs", "Design backend systems"],
    "domain": "FinTech",
    "education": "Bachelor's in CS",
    "experience_max_years": 7,
}


def test_the_weights_add_up_to_a_hundred() -> None:
    assert sum(scoring.CV_WEIGHTS.values()) == 100


def test_every_part_scored_adds_up_to_its_weight_times_what_was_found() -> None:
    judged = [
        item("SKILL", "Python", M),
        item("SKILL", "FastAPI", U),
        item("EXPERIENCE", "4 years", M, minimum_years=4),
        item("SKILL", "AWS", X, necessity="PREFERRED"),
        item(rubric.RESPONSIBILITY, "Build REST APIs", M),
        item(rubric.RESPONSIBILITY, "Design backend systems", X),
        item(rubric.DOMAIN, "FinTech", M),
        item(rubric.EDUCATION, "Bachelor's in CS", M),
        item(rubric.ACHIEVEMENT, "results", U),
    ]

    scored = rubric.breakdown(judged, {"total_experience": {"years": 5}}, PROFILE)

    assert scored is not None
    parts = scored["parts"]
    assert {part: value["weight"] for part, value in parts.items()} == scoring.CV_WEIGHTS
    # Python found, FastAPI unclear: three quarters of 35.
    assert parts["must_have_skills"]["points"] == 26
    assert parts["relevant_experience"]["points"] == 25
    assert parts["role_match"]["points"] == 8  # one of two duties, 7.5 rounds up
    assert parts["nice_to_have_skills"]["points"] == 0
    assert parts["achievements_projects"]["points"] == 2  # unclear, half of 5, 2.5 rounds to 2
    assert scored["total"] == sum(value["points"] for value in parts.values())
    assert scored["rubric"] == scoring.CV_RUBRIC


def test_a_part_the_opening_never_asks_about_gives_its_points_to_the_rest() -> None:
    scored = rubric.breakdown([item("SKILL", "Python", M)], None, None)

    assert scored is not None
    assert scored["parts"]["must_have_skills"] == {
        "weight": 100,
        "points": 100,
        "items": [{"label": "Python", "verdict": "MATCHED", "evidence": "a quote"}],
    }
    assert scored["total"] == 100


def test_experience_short_of_its_minimum_earns_its_share_of_the_years() -> None:
    judged = [item("EXPERIENCE", "4 years", X, minimum_years=4)]

    scored = rubric.breakdown(judged, {"total_experience": {"years": 3}}, None)

    assert scored is not None and scored["total"] == 75


def test_location_and_experience_past_the_range_are_flags_not_points() -> None:
    judged = [item("SKILL", "Python", M), item("LOCATION", "Pune", U)]

    scored = rubric.breakdown(judged, {"total_experience": {"years": 9}}, PROFILE)

    assert scored is not None and scored["total"] == 100
    assert scored["flags"] == [
        "Location: the CV does not show Pune.",
        "Experience: 9 years, above the 7-year top of the range.",
    ]


def test_the_role_profile_scores_but_never_decides() -> None:
    """A duty the CV does not show lowers the score; it cannot stop a PASS or
    cause a REJECT, which only the requirements decide."""
    requirements = [{"kind": "SKILL", "label": "Python", "necessity": "REQUIRED"}]
    items = [*requirements, *rubric.scoring_items(PROFILE)]
    answers = [Resolved(requirement=r, verdict=X, evidence="") for r in items]
    answers[0] = Resolved(requirement=items[0], verdict=M, evidence="Python at Acme")

    decided = decide_about(
        requirements=requirements, parsed_data=None, answered=answers, profile=PROFILE
    )

    assert decided.decision == ScreeningDecision.PASS
    assert [entry.label for entry in decided.matched] == ["Python"]
    assert decided.breakdown is not None
    assert decided.match_percent == decided.breakdown["total"]
    assert decided.match_percent is not None and decided.match_percent < 100
    assert [i["kind"] for i in rubric.scoring_items(PROFILE)].count(rubric.RESPONSIBILITY) == 2


def test_too_few_must_haves_are_never_passed_by_the_bar() -> None:
    """Measured 2026-10-02: a Java developer scored 63 for a Python role on
    experience and achievements. Under the gate, the HR decides."""
    from app.features.cv_screenings.policy import against_bar, reason_against_bar

    gate = scoring.MUST_HAVE_GATE
    assert against_bar("REVIEW", 63, 60, gate - 9) == ScreeningDecision.REVIEW
    assert against_bar("REVIEW", 63, 60, gate) == ScreeningDecision.PASS
    assert against_bar("REVIEW", 63, 60, None) == ScreeningDecision.PASS
    said = reason_against_bar(
        decision="REVIEW",
        reason="",
        match_percent=63,
        bar=60,
        missing=[],
        uncertain=[],
        must_have_percent=51,
    )
    assert "only 51% of the must-have skills" in said
    scored = rubric.breakdown([item("SKILL", "Python", X), item("SKILL", "Docker", M)], None, None)
    assert scored is not None and scored["must_have_percent"] == 50


def test_a_cv_from_another_country_is_a_flag_that_says_what_the_role_needs() -> None:
    """Never points or a verdict: the CV may be out of date, or the candidate
    moving back. The words follow the opening's work-rights boxes."""
    judged = [item("SKILL", "Python", M)]
    india = {"country": {"value": "IN", "evidence": "Pune"}}

    def flags(place: rubric.Place, parsed: dict[str, Any] | None = india) -> list[str]:
        scored = rubric.breakdown(judged, parsed, None, place)
        assert scored is not None and scored["total"] == 100
        return scored["flags"]

    assert flags(rubric.Place("US")) == [
        "Country: the CV shows India, and this role is in the United States."
    ]
    assert flags(rubric.Place("US", needs_work_rights=True)) == [
        "Country: the CV shows India, and this role needs the right to work in the United States."
    ]
    assert flags(rubric.Place("US", needs_work_rights=True, sponsors_visa=True)) == [
        "Country: the CV shows India. This role is in the United States, and you sponsor a visa."
    ]
    # Remote with no box, the same country, or a CV that does not say: nothing.
    assert flags(rubric.Place("US", remote=True)) == []
    assert flags(rubric.Place("IN", needs_work_rights=True)) == []
    assert flags(rubric.Place("US", needs_work_rights=True), parsed=None) == []
