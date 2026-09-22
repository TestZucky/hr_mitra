"""What the rules can settle on their own (T17.1).

No model, no database, no clock — the whole layer is a function of two pieces
of plain data, so these tests are about the logic and nothing else.

The thing worth protecting is the **asymmetry**. Exactly one check here may say
`NOT_MET`, and only with two numbers in hand: the opening asks for four years,
the CV says two, and no rewording changes that. Everything else answers `MET`
or `UNKNOWN`, because a machine deciding that "Bengaluru" is not "Pune" for
somebody who wrote "open to relocation" three lines later is the single easiest
way for this product to throw away good people.

So most of these tests assert that something is **not** a rejection. That is
not timidity; it is the promise the product is built on, and it is the one that
a later "improvement" to the matching would quietly break.
"""

from typing import Any

import pytest

from app.features.cv_screenings.rules import Checked, Verdict, check_all


def requirement(kind: str, label: str, **extra: Any) -> dict[str, Any]:
    return {
        "kind": kind,
        "label": label,
        "necessity": "REQUIRED",
        "alternatives": [],
        "minimum_years": None,
        **extra,
    }


def detail(value: str, evidence: str = "on the CV") -> dict[str, str]:
    return {"value": value, "evidence": evidence}


def parsed(**overrides: Any) -> dict[str, Any]:
    return {
        "name": detail("Priya Sharma"),
        "email": detail("priya@example.test"),
        "phone_number": None,
        "current_role": detail("Backend Engineer"),
        "location": detail("Pune, Maharashtra"),
        "total_experience": {"years": 5.2, "evidence": "Flipkart, 2019 to 2024"},
        "skills": [detail("Python"), detail("PostgreSQL"), detail("FastAPI")],
        **overrides,
    }


def only(requirements: list[dict[str, Any]], data: dict[str, Any] | None) -> Checked:
    (checked,) = check_all(requirements, data)
    return checked


class TestExperience:
    """The one rule that may reject, and every way it must not."""

    def test_enough_years_overall_is_unknown_and_not_met(self) -> None:
        """**The total is an upper bound, not a measurement of the right
        thing** (T18a.3). Having worked five years says nothing about having
        worked four at what the requirement names — a career changer's eight
        years, seven of them mechanical, would otherwise satisfy "four years of
        software engineering". The model reads the wording instead."""
        checked = only([requirement("EXPERIENCE", "4 years", minimum_years=4)], parsed())

        assert checked.verdict == Verdict.UNKNOWN

    def test_too_few_years_is_the_one_honest_rejection(self) -> None:
        """The TDD's own REJECT example: 2.1 years against a minimum of 4. No
        amount of rewording changes that, which is what makes it a rule rather
        than a question for the model."""
        data = parsed(total_experience={"years": 2.1, "evidence": "Infosys, 2022 to 2024"})

        checked = only([requirement("EXPERIENCE", "4 years", minimum_years=4)], data)

        assert checked.verdict == Verdict.NOT_MET
        assert checked.evidence == "Infosys, 2022 to 2024"

    def test_exactly_the_minimum_is_not_a_rejection(self) -> None:
        """The boundary still matters even though it no longer confirms: one
        day short is a rejection and exactly on it must not be."""
        data = parsed(total_experience={"years": 4.0, "evidence": "four years"})

        assert only([requirement("EXPERIENCE", "4 years", minimum_years=4)], data).verdict == (
            Verdict.UNKNOWN
        )

    def test_a_cv_that_did_not_say_is_unknown_and_not_a_zero(self) -> None:
        """**The mistake this layer exists to avoid.** A missing figure read as
        "no experience" rejects a candidate for how their CV was typeset."""
        data = parsed(total_experience=None)

        assert only([requirement("EXPERIENCE", "4 years", minimum_years=4)], data).verdict == (
            Verdict.UNKNOWN
        )

    def test_an_experience_figure_the_parser_dropped_is_unknown_too(self) -> None:
        """T16.1 drops a figure it judges impossible — a graduation year read as
        a start date. The row then looks exactly like a CV that did not say, and
        both mean "cannot tell"."""
        data = parsed()
        del data["total_experience"]

        assert only([requirement("EXPERIENCE", "4 years", minimum_years=4)], data).verdict == (
            Verdict.UNKNOWN
        )

    def test_a_requirement_with_no_number_is_unknown(self) -> None:
        """ "Solid backend experience" is a real thing to ask for and not a thing
        to measure, so it goes to the model with the CV."""
        checked = only([requirement("EXPERIENCE", "Solid backend experience")], parsed())

        assert checked.verdict == Verdict.UNKNOWN

    def test_a_nonsense_figure_on_the_row_is_not_trusted_as_a_number(self) -> None:
        data = parsed(total_experience={"years": "lots", "evidence": "a while"})

        assert only([requirement("EXPERIENCE", "4 years", minimum_years=4)], data).verdict == (
            Verdict.UNKNOWN
        )


class TestSkills:
    def test_a_skill_the_cv_names_is_met(self) -> None:
        checked = only([requirement("SKILL", "Python")], parsed())

        assert checked.verdict == Verdict.MET
        assert checked.evidence == "on the CV"

    def test_any_one_alternative_satisfies_the_requirement(self) -> None:
        """ "FastAPI / Flask / Django" is one requirement and not three (T13.1),
        so naming any of them meets it."""
        asked = requirement("SKILL", "FastAPI, Flask or Django", alternatives=["Flask", "FastAPI"])

        assert only([asked], parsed()).verdict == Verdict.MET

    def test_a_skill_the_cv_does_not_name_is_unknown_and_never_not_met(self) -> None:
        """A CV that does not list Kubernetes may still describe running one.
        That is precisely the question T17.2 was added to answer, and a rule
        that answered it here would be guessing."""
        checked = only([requirement("SKILL", "Kubernetes")], parsed())

        assert checked.verdict == Verdict.UNKNOWN
        assert checked.evidence is None

    def test_java_does_not_match_javascript(self) -> None:
        """**The substring version of this check is a bug with a name.** It
        would report a Java requirement as met by every frontend CV in the
        batch, with a quote that says JavaScript."""
        data = parsed(skills=[detail("JavaScript"), detail("TypeScript")])

        assert only([requirement("SKILL", "Java")], data).verdict == Verdict.UNKNOWN

    def test_a_skill_named_inside_a_longer_line_is_met(self) -> None:
        data = parsed(skills=[detail("Python, Go, PostgreSQL, Redis, Kafka")])

        assert only([requirement("SKILL", "PostgreSQL")], data).verdict == Verdict.MET

    def test_punctuation_and_case_do_not_decide_anything(self) -> None:
        data = parsed(skills=[detail("rest-apis")])

        assert only([requirement("SKILL", "REST APIs")], data).verdict == Verdict.MET

    def test_the_job_title_counts_as_a_claim(self) -> None:
        """ "Senior Python Developer" names a skill as surely as a list does."""
        data = parsed(skills=[], current_role=detail("Senior Python Developer"))

        assert only([requirement("SKILL", "Python")], data).verdict == Verdict.MET

    def test_a_certification_is_checked_the_same_way(self) -> None:
        data = parsed(skills=[detail("AWS Solutions Architect Associate")])

        assert only([requirement("CERTIFICATION", "AWS Solutions Architect")], data).verdict == (
            Verdict.MET
        )


class TestLocation:
    def test_the_right_place_is_met(self) -> None:
        checked = only([requirement("LOCATION", "Pune")], parsed())

        assert checked.verdict == Verdict.MET

    def test_the_wrong_place_is_unknown_and_never_a_rejection(self) -> None:
        """**Never `NOT_MET`.** A CV saying Bengaluru against an opening in Pune
        is not a candidate who fails — they may be relocating, may work
        remotely, or may have written down where they were born. The model
        reads the rest of the CV and the HR reads the answer."""
        data = parsed(location=detail("Bengaluru, Karnataka"))

        assert only([requirement("LOCATION", "Pune")], data).verdict == Verdict.UNKNOWN

    def test_a_cv_with_no_location_is_unknown(self) -> None:
        data = parsed(location=None)

        assert only([requirement("LOCATION", "Pune")], data).verdict == Verdict.UNKNOWN


class TestCheckAll:
    def test_the_answers_come_back_in_the_order_the_opening_asks(self) -> None:
        """The HR wrote that order (T13.3) and reads the result against it."""
        asked = [
            requirement("SKILL", "Python"),
            requirement("EXPERIENCE", "4 years", minimum_years=4),
            requirement("SKILL", "AWS"),
        ]

        checked = check_all(asked, parsed())

        assert [item.label for item in checked] == ["Python", "4 years", "AWS"]
        assert [item.verdict for item in checked] == [
            Verdict.MET,
            # Enough years overall, which is not the same as enough of the
            # right kind — the model settles it (T18a.3).
            Verdict.UNKNOWN,
            Verdict.UNKNOWN,
        ]

    def test_a_cv_nothing_was_parsed_from_is_unknown_throughout(self) -> None:
        """Not `NOT_MET` throughout. The difference between a candidate nobody
        could read and a candidate who does not qualify is the whole of T15.2's
        REVIEW, and this layer must not undo it."""
        asked = [
            requirement("EXPERIENCE", "4 years", minimum_years=4),
            requirement("SKILL", "Python"),
            requirement("LOCATION", "Pune"),
        ]

        checked = check_all(asked, None)

        assert {item.verdict for item in checked} == {Verdict.UNKNOWN}

    def test_an_opening_that_asks_for_nothing_is_answered_with_nothing(self) -> None:
        assert check_all([], parsed()) == []

    def test_a_kind_nothing_here_knows_about_is_not_guessed_at(self) -> None:
        """A fifth kind would arrive from a `jobs.requirements` row written by a
        future version. Answering `UNKNOWN` sends it to the model; answering
        anything else would be inventing a check nobody wrote."""
        checked = only([requirement("LANGUAGE", "Marathi")], parsed())

        assert checked.verdict == Verdict.UNKNOWN


def test_the_tdd_worked_example_leaves_only_aws_unsettled() -> None:
    """The TDD's PASS case, as far as rules can take it: Python, REST APIs,
    FastAPI and SQL all met; the experience and AWS unresolved — which is what
    T17.2 is asked about and what T17.3 turns into a decision.

    The experience is `UNKNOWN` rather than `MET` since T18a.3: 5.2 years
    overall clears a four-year minimum, and says nothing about four years of
    the kind this opening names.

    It is a `PASS` in the TDD because AWS is preferred. **Nothing here knows
    that**: the rules report per requirement and the policy reads `necessity`.
    """
    asked = [
        requirement("EXPERIENCE", "4 years", minimum_years=4),
        requirement("SKILL", "Python"),
        requirement("SKILL", "REST APIs"),
        requirement("SKILL", "FastAPI, Flask or Django", alternatives=["FastAPI", "Flask"]),
        requirement("SKILL", "SQL"),
        requirement("SKILL", "AWS", necessity="PREFERRED"),
    ]
    data = parsed(
        skills=[
            detail("Python", "Python, Go, PostgreSQL"),
            detail("REST APIs", "Owned the partner-facing REST APIs"),
            detail("FastAPI", "Rewrote the catalogue service in FastAPI"),
            detail("SQL", "PostgreSQL schema design"),
        ]
    )

    checked = check_all(asked, data)

    assert [(item.label, item.verdict) for item in checked] == [
        ("4 years", Verdict.UNKNOWN),
        ("Python", Verdict.MET),
        ("REST APIs", Verdict.MET),
        ("FastAPI, Flask or Django", Verdict.MET),
        ("SQL", Verdict.MET),
        ("AWS", Verdict.UNKNOWN),
    ]
    assert all(item.evidence for item in checked if item.verdict == Verdict.MET)


@pytest.mark.parametrize(
    ("label", "claim", "expected"),
    [
        ("Go", "Go", Verdict.MET),
        ("Go", "Golang", Verdict.UNKNOWN),
        ("Go", "MongoDB", Verdict.UNKNOWN),
        ("C++", "C++ and Rust", Verdict.MET),
        ("Node.js", "node js", Verdict.MET),
        ("React", "React Native", Verdict.MET),
        ("React Native", "React", Verdict.UNKNOWN),
    ],
)
def test_matching_is_strict_and_a_near_miss_costs_a_model_call(
    label: str, claim: str, expected: Verdict
) -> None:
    """Each of these is a real shape of near miss. **A near miss becoming
    `UNKNOWN` costs one model call; a loose match becomes a `MET` nobody
    checked** — so the cases that go the "wrong" way here are going the safe
    way, and T17.2 has the CV in front of it.

    `React` matching `React Native` is the one that goes the other way, and it
    is honest: somebody doing React Native is doing React.
    """
    data = parsed(skills=[detail(claim)], current_role=None)

    assert only([requirement("SKILL", label)], data).verdict == expected
