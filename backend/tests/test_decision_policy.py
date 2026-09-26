"""PASS, REJECT or REVIEW, decided in code (T17.3).

**The TDD's three worked examples are the acceptance criterion**, and they are
the last three tests in this file. Everything above them is the reasoning that
has to hold for those three to be right rather than coincidental.

The rule the whole product rests on is negative, so most of these tests are
too: **a model's opinion never rejects anybody.** Only the rule layer can
produce a rejection, and only from arithmetic — an opening asking for four
years against a CV showing two. A model saying "missing" produces the same
`MISSING` verdict on the same list and must not have the same consequence,
which is why that distinction is carried explicitly through the policy rather
than inferred from the verdict.

Preferred items never decide anything at all. That is what makes the TDD's own
first example a PASS *with AWS missing*.
"""

from typing import Any

import pytest

from app.features.cv_screenings.matching import MatchVerdict, Resolved
from app.features.cv_screenings.model import ScreeningDecision
from app.features.cv_screenings.policy import (
    Outcome,
    against_bar,
    combine,
    decide,
    reason_against_bar,
)
from app.features.cv_screenings.rules import Checked, Verdict


def requirement(label: str, **extra: Any) -> dict[str, Any]:
    return {
        "kind": "SKILL",
        "label": label,
        "necessity": "REQUIRED",
        "alternatives": [],
        "minimum_years": None,
        **extra,
    }


def matched(label: str, evidence: str = "on the CV", **extra: Any) -> Outcome:
    return Outcome(requirement(label, **extra), MatchVerdict.MATCHED, evidence)


def missing(label: str, **extra: Any) -> Outcome:
    """Missing because a *model* said so — which never rejects anybody."""
    return Outcome(requirement(label, **extra), MatchVerdict.MISSING, None)


def failed_a_rule(label: str, **extra: Any) -> Outcome:
    """Missing because arithmetic said so. The only thing that can reject."""
    return Outcome(requirement(label, **extra), MatchVerdict.MISSING, "quote", failed_a_rule=True)


def uncertain(label: str, **extra: Any) -> Outcome:
    return Outcome(requirement(label, **extra), MatchVerdict.UNCERTAIN, None)


class TestTheDecision:
    def test_every_required_item_matched_is_a_pass(self) -> None:
        decided = decide([matched("Python"), matched("SQL")])

        assert decided.decision == ScreeningDecision.PASS
        assert [item.label for item in decided.matched] == ["Python", "SQL"]

    def test_a_rule_that_failed_is_the_only_thing_that_rejects(self) -> None:
        decided = decide([matched("Python"), failed_a_rule("4 years", minimum_years=4)])

        assert decided.decision == ScreeningDecision.REJECT

    def test_a_model_saying_missing_does_not_reject(self) -> None:
        """**The distinction this policy exists to carry.** A model's opinion
        produces the same `MISSING` on the same list as arithmetic does, and it
        must not have the same consequence — so a required item the model
        could not find sends the candidate to a person, not to the bin."""
        decided = decide([matched("Python"), missing("Kubernetes")])

        assert decided.decision == ScreeningDecision.REVIEW
        assert [item.label for item in decided.missing] == ["Kubernetes"]

    def test_anything_unsettled_is_a_review(self) -> None:
        decided = decide([matched("Python"), uncertain("4 years", minimum_years=4)])

        assert decided.decision == ScreeningDecision.REVIEW

    def test_a_preferred_item_never_decides_anything(self) -> None:
        """Missing and uncertain preferred items are shown and ignored. That is
        what makes the TDD's first example a PASS with AWS missing."""
        decided = decide(
            [
                matched("Python"),
                missing("AWS", necessity="PREFERRED"),
                uncertain("Kafka", necessity="PREFERRED"),
            ]
        )

        assert decided.decision == ScreeningDecision.PASS
        assert [item.label for item in decided.missing] == ["AWS"]
        assert [item.label for item in decided.uncertain] == ["Kafka"]

    def test_a_preferred_item_that_failed_a_rule_still_does_not_reject(self) -> None:
        """A preferred minimum is a strange thing for an HR to write, and the
        answer to it is not a rejection — `necessity` is read before
        `failed_a_rule`, in that order, on purpose."""
        decided = decide(
            [matched("Python"), failed_a_rule("2 years", necessity="PREFERRED", minimum_years=2)]
        )

        assert decided.decision == ScreeningDecision.PASS

    def test_an_opening_that_asks_for_nothing_screens_nobody(self) -> None:
        """Rubber-stamping every CV as a PASS would be technically consistent
        and useless. The honest answer is that there was nothing to screen
        against — so a person reads it."""
        decided = decide([])

        assert decided.decision == ScreeningDecision.REVIEW
        assert "does not list any requirements" in decided.reason

    def test_an_opening_of_only_preferred_items_screens_nobody_either(self) -> None:
        decided = decide([matched("AWS", necessity="PREFERRED")])

        assert decided.decision == ScreeningDecision.REVIEW


class TestTheReason:
    """Always written, and specific enough to act on. A decision the HR cannot
    understand is not one they can act on, and a REVIEW that says "needs
    review" wastes the whole minute it costs."""

    def test_a_rejection_says_the_arithmetic(self) -> None:
        """ "Does not meet the requirements" is a sentence an HR cannot check
        and a candidate cannot be told. Every rejection this product makes is
        arithmetic, so the arithmetic is what it says."""
        decided = decide(
            [failed_a_rule("4 years", minimum_years=4)],
            {"total_experience": {"years": 2.1, "evidence": "Infosys, 2022 to 2024"}},
        )

        assert decided.reason == (
            "The CV shows 2.1 years of experience. This opening asks for a minimum of 4."
        )

    def test_a_rejection_without_the_numbers_still_names_what_failed(self) -> None:
        decided = decide([failed_a_rule("4 years", minimum_years=4)], None)

        assert "4 years" in decided.reason

    def test_a_pass_names_what_was_preferred_and_not_shown(self) -> None:
        """The HR is about to phone this person, and "AWS is preferred and not
        shown" is something to ask them about."""
        decided = decide([matched("Python"), missing("AWS", necessity="PREFERRED")])

        assert "Every requirement this opening treats as necessary is met" in decided.reason
        assert "AWS" in decided.reason

    def test_a_clean_pass_claims_nothing_extra(self) -> None:
        decided = decide([matched("Python")])

        assert decided.reason.endswith("with evidence from the CV.")

    def test_a_review_names_what_a_person_has_to_look_at(self) -> None:
        decided = decide([uncertain("4 years", minimum_years=4), missing("Kubernetes")])

        assert "does not show Kubernetes" in decided.reason
        assert "does not settle 4 years" in decided.reason


class TestTheMatchPercent:
    """D17: arithmetic over the opening's own requirements, beside the verdict
    and never inside it. Required weighs 2, preferred 1; a match earns in full,
    an unsettled item half, a missing one nothing."""

    def test_everything_matched_is_a_hundred(self) -> None:
        assert decide([matched("Python"), matched("SQL")]).match_percent == 100

    def test_an_unsettled_item_earns_half_and_a_missing_one_nothing(self) -> None:
        # Four required items, weight 8: 2 + 2 + 1 + 0 = 5 of 8.
        decided = decide([matched("Python"), matched("SQL"), uncertain("Go"), missing("Rust")])

        assert decided.match_percent == 63  # 62.5: halves round up, as a person would

    def test_a_preferred_item_weighs_half_a_required_one(self) -> None:
        # Required matched (2) + preferred missing (0 of 1) = 2 of 3.
        decided = decide([matched("Python"), missing("AWS", necessity="PREFERRED")])

        assert decided.match_percent == 67
        # And it still passes: a preferred item decides nothing.
        assert decided.decision == ScreeningDecision.PASS

    def test_a_rejection_keeps_the_percent_it_earned(self) -> None:
        """The % says how much was found and the verdict what that means. A
        REJECT at 50% is still a REJECT — the bar (T39.2) excludes it, not the
        number."""
        decided = decide([matched("Python"), failed_a_rule("4 years", minimum_years=4)])

        assert decided.decision == ScreeningDecision.REJECT
        assert decided.match_percent == 50

    def test_no_requirements_is_no_percent_rather_than_zero(self) -> None:
        decided = decide([])

        assert decided.match_percent is None
        assert decided.decision == ScreeningDecision.REVIEW


class TestCombine:
    """Folding the model's answers into the rules' own."""

    def test_the_rules_are_not_revisited(self) -> None:
        """What arithmetic settled is not a thing to ask an opinion about."""
        checked = [
            Checked(requirement("Python"), Verdict.MET, "Python, Go"),
            Checked(requirement("4 years", minimum_years=4), Verdict.NOT_MET, "two years"),
        ]

        outcomes = combine(checked, [])

        assert [item.verdict for item in outcomes] == [
            MatchVerdict.MATCHED,
            MatchVerdict.MISSING,
        ]
        assert outcomes[0].evidence == "Python, Go"
        # And the rejection signal survives the fold, which is the whole job.
        assert outcomes[1].failed_a_rule is True
        assert outcomes[0].failed_a_rule is False

    def test_the_models_answers_fill_the_gaps_and_only_the_gaps(self) -> None:
        """The model answers about every requirement, in the opening's order —
        the rules run on facts from the same call — and only the answers about
        what the rules left `UNKNOWN` are read. Its word on Python, which the
        CV names, changes nothing."""
        checked = [
            Checked(requirement("Python"), Verdict.MET, "Python"),
            Checked(requirement("AWS"), Verdict.UNKNOWN),
            Checked(requirement("Kubernetes"), Verdict.UNKNOWN),
        ]
        answered = [
            Resolved(requirement("Python"), MatchVerdict.MISSING),
            Resolved(requirement("AWS"), MatchVerdict.MISSING),
            Resolved(requirement("Kubernetes"), MatchVerdict.MATCHED, "Ran it on EKS"),
        ]

        outcomes = combine(checked, answered)

        assert [(item.label, item.verdict) for item in outcomes] == [
            ("Python", MatchVerdict.MATCHED),
            ("AWS", MatchVerdict.MISSING),
            ("Kubernetes", MatchVerdict.MATCHED),
        ]
        assert outcomes[0].evidence == "Python"
        assert outcomes[2].evidence == "Ran it on EKS"

    def test_a_gap_the_model_never_answered_stays_uncertain(self) -> None:
        """A model that answered nothing at all — because it could not be
        reached — must not turn every open question into a shortfall."""
        checked = [Checked(requirement("AWS"), Verdict.UNKNOWN)]

        outcomes = combine(checked, [])

        assert outcomes[0].verdict == MatchVerdict.UNCERTAIN
        assert outcomes[0].failed_a_rule is False

    def test_nothing_the_model_says_can_make_a_rejection(self) -> None:
        """A `Resolved` has no way to set `failed_a_rule`, and this is the test
        that says so: the flag is set in exactly one place, from the rule
        layer's own `NOT_MET`."""
        checked = [Checked(requirement("Python"), Verdict.UNKNOWN)]
        resolved = [Resolved(requirement("Python"), MatchVerdict.MISSING)]

        outcomes = combine(checked, resolved)

        assert outcomes[0].failed_a_rule is False
        assert decide(outcomes).decision == ScreeningDecision.REVIEW


class TestTheTddWorkedExamples:
    """The acceptance criterion, word for word: 5.2 years → PASS with AWS
    missing; 2.1 years → REJECT; unclear experience → REVIEW."""

    def test_five_point_two_years_passes_with_aws_missing(self) -> None:
        outcomes = [
            matched("4 years experience", "Flipkart, 2019 to 2024", minimum_years=4),
            matched("Python", "Python, Go, PostgreSQL"),
            matched("REST APIs", "Owned the partner-facing REST API"),
            matched("FastAPI", "Rewrote the catalogue service in FastAPI"),
            matched("SQL", "PostgreSQL schema design"),
            missing("AWS", necessity="PREFERRED"),
        ]

        decided = decide(outcomes, {"total_experience": {"years": 5.2, "evidence": "2019 to 2024"}})

        assert decided.decision == ScreeningDecision.PASS
        assert [item.label for item in decided.matched] == [
            "4 years experience",
            "Python",
            "REST APIs",
            "FastAPI",
            "SQL",
        ]
        assert [item.label for item in decided.missing] == ["AWS"]
        assert decided.uncertain == []
        # Every tick has the words behind it (T17.2, T14.5).
        assert all(item.evidence for item in decided.matched)

    def test_two_point_one_years_is_rejected(self) -> None:
        outcomes = [
            failed_a_rule("4 years experience", minimum_years=4),
            matched("Python", "Python and Java"),
        ]

        decided = decide(outcomes, {"total_experience": {"years": 2.1, "evidence": "2022 to 2024"}})

        assert decided.decision == ScreeningDecision.REJECT
        assert "2.1 years" in decided.reason
        assert "minimum of 4" in decided.reason

    def test_an_unclear_cv_is_reviewed(self) -> None:
        """ "CV mentions Python development but doesn't clearly establish the
        candidate's total professional experience." The rules could not settle
        the years and the model could not either — and the answer to that is a
        person, not a guess in either direction."""
        outcomes = [
            matched("Python", "Python development"),
            uncertain("4 years experience", minimum_years=4),
        ]

        decided = decide(outcomes, {})

        assert decided.decision == ScreeningDecision.REVIEW
        assert [item.label for item in decided.uncertain] == ["4 years experience"]
        assert "4 years experience" in decided.reason


# --- Against the HR's bar (D23) -------------------------------------------------


@pytest.mark.parametrize(
    ("decision", "percent", "bar", "expected"),
    [
        (ScreeningDecision.PASS, 60, 60, ScreeningDecision.PASS),
        (ScreeningDecision.REVIEW, 95, 60, ScreeningDecision.PASS),
        (ScreeningDecision.PASS, 59, 60, ScreeningDecision.REVIEW),
        (ScreeningDecision.PASS, 55, 60, ScreeningDecision.REVIEW),
        (ScreeningDecision.PASS, 54, 60, ScreeningDecision.REJECT),
        # A failed hard rule is REJECT at any %.
        (ScreeningDecision.REJECT, 99, 60, ScreeningDecision.REJECT),
        # Nothing to compare: the screening's own decision stands.
        (ScreeningDecision.REVIEW, None, 60, ScreeningDecision.REVIEW),
        (ScreeningDecision.PASS, 30, None, ScreeningDecision.PASS),
        # A bar under five has no grey area below zero to fall into.
        (ScreeningDecision.PASS, 0, 3, ScreeningDecision.REVIEW),
    ],
)
def test_the_bar_decides_what_the_list_says(
    decision: ScreeningDecision, percent: int | None, bar: int | None, expected: ScreeningDecision
) -> None:
    assert against_bar(decision, percent, bar) == expected


def test_a_grey_area_reason_names_what_the_cv_left_open() -> None:
    """A REVIEW is a person's to decide, so the sentence says what to look for
    rather than only the arithmetic."""
    reason = reason_against_bar(
        decision=ScreeningDecision.PASS,
        reason="engine's own sentence",
        match_percent=57,
        bar=60,
        missing=[{"label": "Mumbai"}],
        uncertain=[{"label": "SEO"}, {"label": "WordPress"}],
    )

    assert reason == (
        "57% match, within 5 points under your 60% bar, so it is yours to decide. "
        "Not shown: Mumbai; unclear: SEO, WordPress."
    )


def test_a_failed_rule_keeps_the_rule_s_own_sentence() -> None:
    """It says exactly what failed, which "62% match" would hide."""
    said = "The CV shows 0.67 years of experience. This opening asks for a minimum of 2."

    assert (
        reason_against_bar(
            decision=ScreeningDecision.REJECT,
            reason=said,
            match_percent=62,
            bar=50,
            missing=[],
            uncertain=[],
        )
        == said
    )
