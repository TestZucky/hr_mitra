"""The opening's form written into its requirements in code (2026-10-05):
the form wins over the description, with no second model call."""

from typing import Any

import pytest

from app.features.jobs.requirements import apply_form


def _item(kind: str, label: str, years: float | None = None, **extra: Any) -> dict[str, Any]:
    return {
        "kind": kind,
        "label": label,
        "necessity": extra.get("necessity", "REQUIRED"),
        "alternatives": extra.get("alternatives", []),
        "minimum_years": years,
    }


COOK = [
    _item("EXPERIENCE", "3 years as a cook in a home or restaurant", 3),
    _item("SKILL", "Maharashtrian cooking"),
    _item("LOCATION", "Pune", alternatives=["willing to relocate to Pune"]),
]


def _apply(
    stored: list[dict[str, Any]] = COOK,
    profile: dict[str, Any] | None = None,
    **form: str | None,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    fields: dict[str, str | None] = {
        "location": None,
        "work_mode": None,
        "experience": None,
        "notice_period": None,
    }
    fields.update(form)
    return apply_form(stored, profile if profile is not None else {}, **fields)


def _of(stored: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    return [item for item in stored if item["kind"] == kind]


def test_an_empty_form_changes_nothing() -> None:
    assert _apply() == (COOK, {})


@pytest.mark.parametrize(
    ("experience", "minimum", "maximum"),
    [
        ("4-6 years", 4, 6),
        ("4 to 6 years", 4, 6),
        ("5+ years", 5, None),
        ("4 years", 4, 4),
        ("1 year", 1, 1),
    ],
)
def test_the_forms_experience_sets_the_minimum_and_the_top(
    experience: str, minimum: float, maximum: float | None
) -> None:
    stored, profile = _apply(experience=experience)

    [entry] = _of(stored, "EXPERIENCE")
    assert entry["minimum_years"] == minimum
    # The label keeps the JD's words, with its own number changed.
    assert entry["label"] == f"{minimum:g} years as a cook in a home or restaurant"
    assert (profile or {}).get("experience_max_years") == maximum


def test_a_fresher_opening_asks_for_no_experience() -> None:
    stored, profile = _apply(experience="Fresher")

    assert _of(stored, "EXPERIENCE") == []
    assert profile == {"experience_max_years": 0}


def test_up_to_a_number_sets_only_the_top() -> None:
    stored, profile = _apply(experience="Up to 4 years")

    assert _of(stored, "EXPERIENCE") == _of(COOK, "EXPERIENCE")
    assert profile == {"experience_max_years": 4}


def test_experience_the_jd_never_asked_for_is_added() -> None:
    stored, _ = _apply([_item("SKILL", "Cooking")], experience="2-4 years")

    assert _of(stored, "EXPERIENCE") == [_item("EXPERIENCE", "2+ years of experience", 2.0)]


def test_experience_the_form_cannot_read_changes_nothing() -> None:
    assert _apply(experience="a few years") == (COOK, {})


def test_a_city_the_jd_already_names_keeps_what_it_accepts() -> None:
    stored, _ = _apply(location="Pune, India", work_mode="ONSITE")

    assert _of(stored, "LOCATION") == _of(COOK, "LOCATION")


def test_a_new_city_replaces_the_old_and_what_it_accepted() -> None:
    stored, _ = _apply(location="Mumbai, India", work_mode="ONSITE")

    assert _of(stored, "LOCATION") == [_item("LOCATION", "Mumbai")]
    assert _of(stored, "SKILL") == _of(COOK, "SKILL")


def test_a_remote_role_asks_for_no_place() -> None:
    stored, _ = _apply(location="Pune, India", work_mode="REMOTE")

    assert _of(stored, "LOCATION") == []


@pytest.mark.parametrize(
    ("notice", "days"),
    [("Immediate", 0), ("30 days", 30), ("2 months", 60), ("3 weeks", 21), ("soon", None)],
)
def test_the_notice_period_sets_the_longest_notice_accepted(notice: str, days: int | None) -> None:
    _, profile = _apply(notice_period=notice)

    assert (profile or {}).get("max_notice_days") == days


def test_what_was_stored_is_not_changed_in_place() -> None:
    before = [dict(item) for item in COOK]

    _apply(experience="6+ years", location="Mumbai", work_mode="ONSITE")

    assert before == COOK
