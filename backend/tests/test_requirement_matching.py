"""The model's view of each requirement, from the one call that reads a CV (T17.2).

Two kinds of test here, and they are about different things.

**What is enforced in code**, which is most of it: a `MATCHED` with no quote
becomes `UNCERTAIN`, an item the model skipped becomes `UNCERTAIN`, and answers
are paired with requirements by number, across every opening the CV was
asked about. The prompt asks for the first of those as well, and a prompt is a
request; this is the layer where it is true.

**What leaves the process**, asserted against the recorded call rather than
against the answer: the CV goes as data and never into the prompt, and nothing
is told about which requirements the opening treats as mandatory.

What a real model makes of a real CV is **T18's** to measure. Nothing that
stands in front of a script can say anything about matching quality, and these
tests do not pretend to.
"""

import asyncio
from datetime import date
from typing import Any

from app.core.llm import FakeLlmClient, load_prompt
from app.features.applications import candidates
from app.features.applications.candidates import CvReading, ParsedCandidate
from app.features.cv_screenings.matching import (
    NO_REQUIREMENTS,
    Match,
    MatchVerdict,
    Opening,
    Resolved,
    answered,
    render,
)

A_CV = """Priya Sharma, Backend Engineer at Flipkart
Built services on Postgres and wrote REST services for partners.
Ran the cluster on EKS.
"""

NOBODY = ParsedCandidate(
    name=None,
    email=None,
    phone_number=None,
    current_role=None,
    location=None,
    country=None,
    total_experience=None,
    skills=[],
)


def requirement(label: str, **extra: Any) -> dict[str, Any]:
    return {
        "kind": "SKILL",
        "label": label,
        "necessity": "REQUIRED",
        "alternatives": [],
        "minimum_years": None,
        **extra,
    }


def one_opening(*requirements: dict[str, Any]) -> list[Opening]:
    return [Opening(title="Backend Engineer", requirements=list(requirements))]


def split(requirements: list[dict[str, Any]], *matches: Match) -> list[Resolved]:
    """The answers for a single opening, as `read` hands them on."""
    (only,) = answered(one_opening(*requirements), matches)
    return only


def reading(*matches: Match) -> FakeLlmClient:
    fake = FakeLlmClient()
    fake.script(CvReading(candidate=NOBODY, matches=list(matches)))
    return fake


class TestWhatIsEnforcedInCode:
    def test_a_match_carries_the_quote_it_was_matched_on(self) -> None:
        (resolved,) = split(
            [requirement("PostgreSQL")],
            Match(index=0, verdict=MatchVerdict.MATCHED, evidence="Built services on Postgres"),
        )

        assert resolved.verdict == MatchVerdict.MATCHED
        assert resolved.evidence == "Built services on Postgres"

    def test_a_match_with_no_quote_is_downgraded_to_uncertain(self) -> None:
        """**The rule the prompt only asks for.** A match nobody can check is
        worse than no match: it reaches the HR as a tick with nothing behind it,
        and it is the one thing this card is not allowed to show (T14.5)."""
        (resolved,) = split(
            [requirement("PostgreSQL")],
            Match(index=0, verdict=MatchVerdict.MATCHED, evidence="   "),
        )

        assert resolved.verdict == MatchVerdict.UNCERTAIN
        assert resolved.evidence is None

    def test_a_quote_offered_alongside_missing_is_not_kept(self) -> None:
        """A model showing its working for an absence is not evidence of
        anything, and it would read on the card as though it were."""
        (resolved,) = split(
            [requirement("AWS")],
            Match(index=0, verdict=MatchVerdict.MISSING, evidence="no mention of AWS anywhere"),
        )

        assert resolved.verdict == MatchVerdict.MISSING
        assert resolved.evidence is None

    def test_an_item_the_model_skipped_is_uncertain_and_not_missing(self) -> None:
        """It did not say the CV lacks this, it said nothing at all, and those
        reach the HR as different sentences."""
        resolved = split(
            [requirement("PostgreSQL"), requirement("Kubernetes")],
            Match(index=0, verdict=MatchVerdict.MATCHED, evidence="Postgres"),
        )

        assert [item.verdict for item in resolved] == [
            MatchVerdict.MATCHED,
            MatchVerdict.UNCERTAIN,
        ]

    def test_answers_are_paired_by_number_and_not_by_label(self) -> None:
        """Pairing on the label would mean trusting the model to echo a string
        exactly, and an answer about "Python 3" for a requirement that said
        "Python" would be dropped or attached to the wrong row, silently."""
        resolved = split(
            [requirement("Django"), requirement("Kubernetes")],
            Match(index=1, verdict=MatchVerdict.MATCHED, evidence="Ran the cluster on EKS"),
            Match(index=0, verdict=MatchVerdict.MISSING, evidence=""),
        )

        assert [(item.requirement["label"], item.verdict) for item in resolved] == [
            ("Django", MatchVerdict.MISSING),
            ("Kubernetes", MatchVerdict.MATCHED),
        ]

    def test_answers_go_back_to_the_opening_they_were_numbered_under(self) -> None:
        """A CV sent without an opening is read against every recruiting one in
        the same call, numbered in one run. An answer attached to the wrong
        opening would place the candidate by somebody else's requirements."""
        openings = [
            Opening(title="Backend", requirements=[requirement("Python"), requirement("AWS")]),
            Opening(title="Data", requirements=[requirement("Spark")]),
        ]

        backend, data = answered(
            openings,
            [
                Match(index=2, verdict=MatchVerdict.MATCHED, evidence="Spark jobs on EMR"),
                Match(index=1, verdict=MatchVerdict.MISSING, evidence=""),
            ],
        )

        assert [item.verdict for item in backend] == [
            MatchVerdict.UNCERTAIN,
            MatchVerdict.MISSING,
        ]
        assert [(item.requirement["label"], item.evidence) for item in data] == [
            ("Spark", "Spark jobs on EMR")
        ]

    def test_an_answer_about_a_requirement_that_was_not_asked_is_ignored(self) -> None:
        resolved = split(
            [requirement("AWS")],
            Match(index=7, verdict=MatchVerdict.MATCHED, evidence="invented"),
            Match(index=0, verdict=MatchVerdict.MISSING, evidence=""),
        )

        assert len(resolved) == 1
        assert resolved[0].verdict == MatchVerdict.MISSING

    def test_the_model_and_prompt_that_answered_come_back(self) -> None:
        """A decision nobody can attribute to a prompt is a decision nobody can
        improve on (T12), and T17.3 stores both on the row."""
        read = asyncio.run(
            candidates.read(
                reading(Match(index=0, verdict=MatchVerdict.MISSING, evidence="")),
                A_CV,
                one_opening(requirement("AWS")),
            )
        )

        assert read.model_name == "fake"
        assert read.prompt_version == candidates.PROMPT_VERSION


class TestWhatLeavesTheProcess:
    def test_the_cv_goes_as_data_and_never_into_the_prompt(self) -> None:
        """T16.2, and it has to keep holding now that one call does both
        halves: this is where a stranger's document meets a model."""
        fake = reading(Match(index=0, verdict=MatchVerdict.MISSING, evidence=""))

        asyncio.run(candidates.read(fake, A_CV, one_opening(requirement("AWS"))))

        (call,) = fake.asked
        assert call.data == A_CV
        assert "Priya Sharma" not in call.prompt

    def test_the_model_is_told_the_kind_but_not_the_necessity(self) -> None:
        """**The distinction, and it is the whole of T18a.2.** `kind` says what
        is being asked, a certificate somebody holds is not a skill they can
        demonstrate, and the model cannot judge the two differently without
        it. `necessity` says how much the answer *matters*, and telling the
        model which items are the important ones is an invitation to try harder
        on those: a thumb on the scale rather than better matching."""
        fake = reading(Match(index=0, verdict=MatchVerdict.MISSING, evidence=""))

        asyncio.run(
            candidates.read(
                fake,
                A_CV,
                one_opening(
                    requirement(
                        "AWS Solutions Architect", kind="CERTIFICATION", necessity="PREFERRED"
                    )
                ),
            )
        )

        (call,) = fake.asked
        assert "[CERTIFICATION] AWS Solutions Architect" in call.prompt
        assert "PREFERRED" not in call.everything_sent()
        assert "REQUIRED" not in call.everything_sent()

    def test_only_the_openings_requirements_are_numbered(self) -> None:
        """Asserted against the **numbered list**, not against the whole
        prompt: the prompt's own examples name technologies, so a search of
        everything sent would be testing the wording of the instructions rather
        than what was asked about."""
        fake = reading(Match(index=0, verdict=MatchVerdict.MISSING, evidence=""))

        asyncio.run(candidates.read(fake, A_CV, one_opening(requirement("Elasticsearch"))))

        numbered = [
            line
            for line in fake.asked[0].prompt.splitlines()
            if line.strip().startswith(("0.", "1.", "2."))
        ]
        assert numbered == ["0. [SKILL] Elasticsearch"]


class TestRender:
    def test_requirements_are_numbered_from_zero_to_match_the_answer(self) -> None:
        prompt = load_prompt(candidates.PROMPT_NAME, candidates.PROMPT_VERSION)

        rendered = render(prompt.text, one_opening(requirement("AWS"), requirement("Kubernetes")))

        assert "0. [SKILL] AWS" in rendered
        assert "1. [SKILL] Kubernetes" in rendered
        assert "{{requirements}}" not in rendered

    def test_numbering_runs_on_across_openings_under_their_titles(self) -> None:
        prompt = load_prompt(candidates.PROMPT_NAME, candidates.PROMPT_VERSION)

        rendered = render(
            prompt.text,
            [
                Opening(title="Backend", requirements=[requirement("Python")]),
                Opening(title="Data", requirements=[requirement("Spark")]),
            ],
        )

        assert "Opening: Backend\n0. [SKILL] Python" in rendered
        assert "Opening: Data\n1. [SKILL] Spark" in rendered

    def test_with_nothing_to_judge_the_model_is_told_so(self) -> None:
        """A CV sent without an opening while none is recruiting is still read,
        the candidate's facts are worth having, but there is nothing to
        judge, and the prompt says so rather than leaving an empty heading."""
        prompt = load_prompt(candidates.PROMPT_NAME, candidates.PROMPT_VERSION)

        rendered = render(prompt.text, [])

        assert NO_REQUIREMENTS in rendered

    def test_alternatives_are_spelled_out_as_any_one_of(self) -> None:
        """ "FastAPI / Flask / Django" is one requirement and not three (T13.1)."""
        prompt = load_prompt(candidates.PROMPT_NAME, candidates.PROMPT_VERSION)

        rendered = render(
            prompt.text,
            one_opening(
                requirement("A web framework", alternatives=["FastAPI", "Flask", "Django"])
            ),
        )

        assert "0. [SKILL] A web framework (any one of: FastAPI, Flask, Django)" in rendered

    def test_the_prompt_has_no_placeholder_for_a_cv(self) -> None:
        """A shape guard, like T16.2's. The day somebody adds one and splices
        the CV in, every other test here still passes, the CV would be in the
        prompt *and* in the message."""
        prompt = load_prompt(candidates.PROMPT_NAME, candidates.PROMPT_VERSION)

        assert "{{cv" not in prompt.text
        rendered = render(prompt.text, one_opening(requirement("AWS")))
        assert "{{" not in rendered

    def test_present_is_measured_to_today(self) -> None:
        """Without a date, "March 2020 - present" has no end, and the model
        hedged on CVs whose dates plainly added up, one run in seven, on the
        evaluation's `pass-experience-only-from-dates`."""
        prompt = load_prompt(candidates.PROMPT_NAME, candidates.PROMPT_VERSION)

        rendered = render(prompt.text, one_opening(requirement("5 years")), today=date(2026, 9, 24))

        assert "today, 2026-09-24" in rendered
