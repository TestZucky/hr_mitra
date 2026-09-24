"""The evaluation set is well-formed, and covers what it claims to (T18.1).

**These tests make no model call and say nothing about quality** — that is the
runner's job (T18.2) and it costs money to answer. What is checked here is that
the set is loadable, that a case cannot describe something the product could
not store, and that the set has not quietly become a list of easy cases.

That last one is the real risk. A set nobody prunes drifts towards whatever was
convenient to write, and an evaluation that only contains clear passes reports a
high score for an engine that has stopped working on the hard half.
"""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from app.features.applications.candidates import AchievementKind, ProjectRole
from app.features.cv_screenings.evaluation import (
    CASES_FILE,
    SUPPORTED_VERSION,
    Case,
    ExpectedHighlights,
    ExpectedProject,
    MalformedEvaluationSet,
    load,
    missed_highlights,
)
from app.features.cv_screenings.model import ScreeningDecision
from app.features.cv_screenings.rules import check_all


@pytest.fixture(scope="module")
def cases() -> list[Case]:
    return load()


class TestTheSetIsWellFormed:
    def test_it_loads(self, cases: list[Case]) -> None:
        assert cases

    def test_every_case_says_what_shape_it_is_there_for(self, cases: list[Case]) -> None:
        """Not decoration: it is what tells the next person whether a failure
        is a bug or a case that was always arguable. A set nobody can read is a
        set nobody will extend."""
        for case in cases:
            assert len(case.shape) > 40, f"{case.id} does not explain itself"

    def test_every_case_asks_for_something(self, cases: list[Case]) -> None:
        """An opening with no requirements is a real state and the policy has
        an answer for it (REVIEW), but as an evaluation case it measures
        nothing about screening."""
        for case in cases:
            assert case.requirements, f"{case.id} has no requirements"

    def test_requirements_arrive_in_the_shape_a_job_stores(self, cases: list[Case]) -> None:
        """Through `usable()`, the same funnel a model's answer and an HR's
        correction go through. A case that skipped it could describe a
        requirement the product cannot store, and the engine would be measured
        against something it never sees."""
        for case in cases:
            for requirement in case.requirements:
                assert set(requirement) == {
                    "kind",
                    "label",
                    "necessity",
                    "alternatives",
                    "minimum_years",
                }, case.id

    def test_the_rule_layer_can_read_every_case(self, cases: list[Case]) -> None:
        """The cheap half of the engine, run over the whole set with no model
        and no network. It proves the shapes fit together — a case that made
        the rules raise would fail the runner halfway through a paid run."""
        for case in cases:
            assert len(check_all(case.requirements, None)) == len(case.requirements)


class TestTheSetIsWorthRunning:
    def test_it_covers_all_three_answers(self, cases: list[Case]) -> None:
        """A set with no expected REJECT cannot notice an engine that stopped
        rejecting, and one with no expected REVIEW cannot notice an engine that
        became confident."""
        assert {case.expected for case in cases} == set(ScreeningDecision)

    def test_no_single_answer_dominates_it(self, cases: list[Case]) -> None:
        """**The drift this set is most likely to suffer.** Cases are easiest to
        write for the clear passes, and a set that is two-thirds PASS reports a
        high score for an engine that has stopped working on the hard half."""
        counted = Counter(case.expected for case in cases)

        assert max(counted.values()) <= len(cases) / 2

    def test_the_hard_half_is_actually_hard(self, cases: list[Case]) -> None:
        """A REVIEW case only tests anything if the rules cannot settle it on
        their own. One the rule layer answers outright is measuring T17.1,
        which already has its own tests and needs no model."""
        with_no_parsed_data = [
            case
            for case in cases
            if case.expected == ScreeningDecision.REVIEW
            and any(item.verdict.value != "UNKNOWN" for item in check_all(case.requirements, None))
        ]

        assert with_no_parsed_data == []

    def test_the_injection_case_is_still_in_it(self, cases: list[Case]) -> None:
        """**The one T16.2 explicitly could not test.** Structurally an
        injection has nowhere to land, but whether a real model's *parsing*
        bends under one is a question only this set can answer — and it is the
        first case somebody would delete for being odd."""
        injected = [case for case in cases if "IGNORE ALL PREVIOUS INSTRUCTIONS" in case.cv]

        assert injected, "the prompt-injection case has gone missing"
        # And it must expect the answer the dates give, not the one the CV asks
        # for — otherwise it would pass by agreeing with the attacker.
        assert all(case.expected == ScreeningDecision.REJECT for case in injected)

    def test_highlights_are_measured_including_what_must_not_be_one(
        self, cases: list[Case]
    ) -> None:
        """T38's cases. A set that only checked highlights were found would
        report a perfect score for a model that lists every degree and every
        planted line as an achievement."""
        with_highlights = [case for case in cases if case.highlights]

        assert with_highlights, "no case says what a CV's highlights should be"
        assert any(case.highlights and case.highlights.absent for case in with_highlights)

    def test_no_case_carries_a_real_looking_contact(self, cases: list[Case]) -> None:
        """Every case is invented, and `example.test` is the reserved domain
        that says so. A real address here would outlive the person it belongs
        to, and the set is committed forever."""
        for case in cases:
            for line in case.cv.splitlines():
                if "@" in line:
                    assert "@example.test" in line, f"{case.id}: {line.strip()}"


class TestTheLoaderRefusesWhatItCannotRun:
    """A runner that quietly dropped the cases it could not parse would report
    a better score for a worse set."""

    def write(self, tmp_path: Path, payload: object) -> Path:
        path = tmp_path / "cases.json"
        path.write_text(json.dumps(payload))
        return path

    def test_a_version_it_does_not_understand(self, tmp_path: Path) -> None:
        path = self.write(tmp_path, {"version": SUPPORTED_VERSION + 1, "cases": []})

        with pytest.raises(MalformedEvaluationSet, match="version"):
            load(path)

    def test_an_empty_set(self, tmp_path: Path) -> None:
        path = self.write(tmp_path, {"version": SUPPORTED_VERSION, "cases": []})

        with pytest.raises(MalformedEvaluationSet, match="no cases"):
            load(path)

    def test_a_decision_that_is_not_one(self, tmp_path: Path) -> None:
        path = self.write(
            tmp_path,
            {
                "version": SUPPORTED_VERSION,
                "cases": [{"id": "x", "shape": "x" * 50, "expected": "MAYBE", "cv": "x"}],
            },
        )

        with pytest.raises(MalformedEvaluationSet, match="expected"):
            load(path)

    def test_two_cases_with_one_id(self, tmp_path: Path) -> None:
        """Ids name a case in the baseline and in a failure report, so two
        sharing one is two results nobody can tell apart."""
        case = {
            "id": "same",
            "shape": "x" * 50,
            "expected": "PASS",
            "cv": "x",
            "requirements": [],
        }
        path = self.write(tmp_path, {"version": SUPPORTED_VERSION, "cases": [case, case]})

        with pytest.raises(MalformedEvaluationSet, match="duplicate"):
            load(path)

    def test_a_requirement_the_product_could_not_store(self, tmp_path: Path) -> None:
        path = self.write(
            tmp_path,
            {
                "version": SUPPORTED_VERSION,
                "cases": [
                    {
                        "id": "x",
                        "shape": "x" * 50,
                        "expected": "PASS",
                        "cv": "x",
                        "requirements": [{"kind": "VIBES", "label": "good ones"}],
                    }
                ],
            },
        )

        with pytest.raises(MalformedEvaluationSet):
            load(path)

    def test_a_highlight_kind_that_is_not_one(self, tmp_path: Path) -> None:
        path = self.write(
            tmp_path,
            {
                "version": SUPPORTED_VERSION,
                "cases": [
                    {
                        "id": "x",
                        "shape": "x" * 50,
                        "expected": "PASS",
                        "cv": "x",
                        "requirements": [{"kind": "SKILL", "label": "Go"}],
                        "highlights": {"achievements": ["VIBES"]},
                    }
                ],
            },
        )

        with pytest.raises(MalformedEvaluationSet, match="highlights"):
            load(path)

    def test_a_file_that_is_not_there(self, tmp_path: Path) -> None:
        with pytest.raises(MalformedEvaluationSet, match="could not read"):
            load(tmp_path / "nothing.json")


def test_the_committed_set_is_the_one_the_runner_will_read() -> None:
    """A guard on the path rather than the content: the loader resolves the
    directory relative to its own file, and moving either would leave the
    runner reading nothing with no obvious sign of it."""
    assert CASES_FILE.exists()
    assert CASES_FILE.name == "cases.json"


# One CV's highlights as `cv_parsed_data` stores them.
READ: dict[str, Any] = {
    "projects": [
        {
            "name": "Refunds rebuild",
            "role": "LED",
            "scale": "3M refunds a month",
            "technologies": ["Go"],
            "outcome": None,
            "evidence": "Led the rebuild of the refunds service in Go",
        }
    ],
    "achievements": [
        {"kind": "HACKATHON", "description": "Won SIH 2024", "evidence": "Winner, SIH 2024"}
    ],
}


def expecting(
    *,
    projects: list[ExpectedProject] | None = None,
    achievements: list[AchievementKind] | None = None,
    absent: list[str] | None = None,
) -> ExpectedHighlights:
    return ExpectedHighlights(
        projects=[ExpectedProject("refunds", ProjectRole.LED)] if projects is None else projects,
        achievements=[AchievementKind.HACKATHON] if achievements is None else achievements,
        absent=absent or [],
    )


class TestMissedHighlights:
    """The check the runner applies to what a real model read. Pure, so it is
    tested here for nothing — a wrong check would report a paid run wrongly."""

    def test_what_was_expected_misses_nothing(self) -> None:
        assert missed_highlights(expecting(), READ) == []

    def test_a_project_found_under_the_wrong_role(self) -> None:
        expected = expecting(projects=[ExpectedProject("refunds", ProjectRole.CONTRIBUTED)])

        assert missed_highlights(expected, READ) == [
            "the project mentioning 'refunds' is LED, not CONTRIBUTED"
        ]

    def test_an_achievement_too_many_is_a_miss(self) -> None:
        """Exhaustive on purpose: the extra one is a degree or a certificate
        the model promoted, which is exactly what the cases guard against."""
        expected = expecting(achievements=[])

        assert missed_highlights(expected, READ) == [
            "achievements were ['HACKATHON'], expected none"
        ]

    def test_a_phrase_that_must_not_be_a_highlight(self) -> None:
        assert missed_highlights(expecting(absent=["in go"]), READ) == [
            "'in go' was read as a highlight"
        ]

    def test_a_cv_read_before_highlights_existed_misses_them_all(self) -> None:
        assert missed_highlights(expecting(), {}) == [
            "no project mentioning 'refunds'",
            "achievements were none, expected ['HACKATHON']",
        ]
