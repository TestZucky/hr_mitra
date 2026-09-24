"""Asking a model what the rules could not settle (T17.2).

Two kinds of test here, and they are about different things.

**What is enforced in code**, which is most of it: a `MATCHED` with no quote
becomes `UNCERTAIN`, an item the model skipped becomes `UNCERTAIN`, and a
model that cannot answer at all leaves everything `UNCERTAIN`. The prompt asks
for the first of those as well, and a prompt is a request — this is the layer
where it is true.

**What leaves the process**, asserted against the recorded call rather than
against the answer: the CV goes as data and never into the prompt, only the
unresolved requirements are asked about, and nothing is told about which of
them the opening treats as mandatory.

What a real model makes of a real CV is **T18's** to measure. Nothing that
stands in front of a script can say anything about matching quality, and these
tests do not pretend to.
"""

import asyncio
from datetime import date
from typing import Any

from app.core.llm import FakeLlmClient, load_prompt
from app.features.cv_screenings.matching import (
    PROMPT_NAME,
    PROMPT_VERSION,
    Match,
    Matches,
    MatchVerdict,
    Resolved,
    render,
    resolve,
)

A_CV = """Priya Sharma, Backend Engineer at Flipkart
Built services on Postgres and wrote REST services for partners.
Ran the cluster on EKS.
"""


def requirement(label: str, **extra: Any) -> dict[str, Any]:
    return {
        "kind": "SKILL",
        "label": label,
        "necessity": "REQUIRED",
        "alternatives": [],
        "minimum_years": None,
        **extra,
    }


def answering(*matches: Match) -> FakeLlmClient:
    fake = FakeLlmClient()
    fake.script(Matches(matches=list(matches)))
    return fake


def asked(
    fake: FakeLlmClient, requirements: list[dict[str, Any]], cv: str = A_CV
) -> list[Resolved]:
    resolved, _, _ = asyncio.run(resolve(fake, requirements=requirements, cv_text=cv))
    return resolved


class TestWhatIsEnforcedInCode:
    def test_a_match_carries_the_quote_it_was_matched_on(self) -> None:
        fake = answering(
            Match(index=0, verdict=MatchVerdict.MATCHED, evidence="Built services on Postgres")
        )

        (resolved,) = asked(fake, [requirement("PostgreSQL")])

        assert resolved.verdict == MatchVerdict.MATCHED
        assert resolved.evidence == "Built services on Postgres"

    def test_a_match_with_no_quote_is_downgraded_to_uncertain(self) -> None:
        """**The rule the prompt only asks for.** A match nobody can check is
        worse than no match: it reaches the HR as a tick with nothing behind it,
        and it is the one thing this card is not allowed to show (T14.5)."""
        fake = answering(Match(index=0, verdict=MatchVerdict.MATCHED, evidence="   "))

        (resolved,) = asked(fake, [requirement("PostgreSQL")])

        assert resolved.verdict == MatchVerdict.UNCERTAIN
        assert resolved.evidence is None

    def test_a_quote_offered_alongside_missing_is_not_kept(self) -> None:
        """A model showing its working for an absence is not evidence of
        anything, and it would read on the card as though it were."""
        fake = answering(
            Match(index=0, verdict=MatchVerdict.MISSING, evidence="no mention of AWS anywhere")
        )

        (resolved,) = asked(fake, [requirement("AWS")])

        assert resolved.verdict == MatchVerdict.MISSING
        assert resolved.evidence is None

    def test_an_item_the_model_skipped_is_uncertain_and_not_missing(self) -> None:
        """It did not say the CV lacks this — it said nothing at all, and those
        reach the HR as different sentences."""
        fake = answering(Match(index=0, verdict=MatchVerdict.MATCHED, evidence="Postgres"))

        resolved = asked(fake, [requirement("PostgreSQL"), requirement("Kubernetes")])

        assert [item.verdict for item in resolved] == [
            MatchVerdict.MATCHED,
            MatchVerdict.UNCERTAIN,
        ]

    def test_answers_are_paired_by_number_and_not_by_label(self) -> None:
        """Pairing on the label would mean trusting the model to echo a string
        exactly, and an answer about "Python 3" for a requirement that said
        "Python" would be dropped or attached to the wrong row — silently."""
        fake = answering(
            Match(index=1, verdict=MatchVerdict.MATCHED, evidence="Ran the cluster on EKS"),
            Match(index=0, verdict=MatchVerdict.MISSING, evidence=""),
        )

        resolved = asked(fake, [requirement("Django"), requirement("Kubernetes")])

        assert [(item.requirement["label"], item.verdict) for item in resolved] == [
            ("Django", MatchVerdict.MISSING),
            ("Kubernetes", MatchVerdict.MATCHED),
        ]

    def test_a_model_that_cannot_answer_leaves_everything_uncertain(self) -> None:
        """Not a failure of the screening. Uncertainty is a state this product
        has a decision for, and T17.3 turns it into REVIEW — a person looks,
        which is exactly what should happen when the machine could not."""
        resolved, model, version = asyncio.run(
            # Nothing scripted, so the fake refuses rather than inventing.
            resolve(FakeLlmClient(), requirements=[requirement("AWS")], cv_text=A_CV)
        )

        assert [item.verdict for item in resolved] == [MatchVerdict.UNCERTAIN]
        # Nothing to attribute, because nothing answered.
        assert model is None
        assert version is None

    def test_an_answer_about_a_requirement_that_was_not_asked_is_ignored(self) -> None:
        fake = answering(
            Match(index=7, verdict=MatchVerdict.MATCHED, evidence="invented"),
            Match(index=0, verdict=MatchVerdict.MISSING, evidence=""),
        )

        resolved = asked(fake, [requirement("AWS")])

        assert len(resolved) == 1
        assert resolved[0].verdict == MatchVerdict.MISSING

    def test_the_model_and_prompt_that_answered_come_back(self) -> None:
        """A decision nobody can attribute to a prompt is a decision nobody can
        improve on (T12) — and T17.3 stores both on the row."""
        fake = answering(Match(index=0, verdict=MatchVerdict.MISSING, evidence=""))

        _, model, version = asyncio.run(
            resolve(fake, requirements=[requirement("AWS")], cv_text=A_CV)
        )

        assert model == "fake"
        assert version == "v3"


class TestWhatLeavesTheProcess:
    def test_the_cv_goes_as_data_and_never_into_the_prompt(self) -> None:
        """Inherited from T16.2 and it has to keep holding here: this is the
        second place a stranger's document meets a model."""
        fake = answering(Match(index=0, verdict=MatchVerdict.MISSING, evidence=""))

        asked(fake, [requirement("AWS")])

        (call,) = fake.asked
        assert call.data == A_CV
        assert "Priya Sharma" not in call.prompt

    def test_nothing_is_asked_when_the_rules_settled_everything(self) -> None:
        """The ordinary case for a tidy CV and an opening that names its
        skills. A call here would be paying for a second opinion on a question
        that already has a deterministic answer."""
        fake = FakeLlmClient()

        resolved, model, version = asyncio.run(resolve(fake, requirements=[], cv_text=A_CV))

        assert resolved == []
        assert fake.asked == []
        assert (model, version) == (None, None)

    def test_the_model_is_told_the_kind_but_not_the_necessity(self) -> None:
        """**The distinction, and it is the whole of T18a.2.** `kind` says what
        is being asked — a certificate somebody holds is not a skill they can
        demonstrate — and the model cannot judge the two differently without
        it. `necessity` says how much the answer *matters*, and telling the
        model which items are the important ones is an invitation to try harder
        on those: a thumb on the scale rather than better matching."""
        fake = answering(Match(index=0, verdict=MatchVerdict.MISSING, evidence=""))

        asked(
            fake,
            [requirement("AWS Solutions Architect", kind="CERTIFICATION", necessity="PREFERRED")],
        )

        (call,) = fake.asked
        assert "[CERTIFICATION] AWS Solutions Architect" in call.prompt
        assert "PREFERRED" not in call.everything_sent()
        assert "REQUIRED" not in call.everything_sent()

    def test_only_the_requirements_asked_about_are_sent(self) -> None:
        """Asserted against the **numbered list**, not against the whole
        prompt: the prompt's own examples name technologies, so a search of
        everything sent would be testing the wording of the instructions rather
        than what was asked about."""
        fake = answering(Match(index=0, verdict=MatchVerdict.MISSING, evidence=""))

        asked(fake, [requirement("Elasticsearch")])

        numbered = [
            line
            for line in fake.asked[0].prompt.splitlines()
            if line.strip().startswith(("0.", "1.", "2."))
        ]
        # Nothing the rules already settled, and nothing from another opening.
        assert numbered == ["0. [SKILL] Elasticsearch"]


class TestRender:
    def test_requirements_are_numbered_from_zero_to_match_the_answer(self) -> None:
        prompt = load_prompt("match_requirements", "v1")

        rendered = render(prompt.text, [requirement("AWS"), requirement("Kubernetes")])

        assert "0. [SKILL] AWS" in rendered
        assert "1. [SKILL] Kubernetes" in rendered
        assert "{{requirements}}" not in rendered

    def test_alternatives_are_spelled_out_as_any_one_of(self) -> None:
        """ "FastAPI / Flask / Django" is one requirement and not three (T13.1)."""
        prompt = load_prompt("match_requirements", "v1")

        rendered = render(
            prompt.text,
            [requirement("A web framework", alternatives=["FastAPI", "Flask", "Django"])],
        )

        assert "0. [SKILL] A web framework (any one of: FastAPI, Flask, Django)" in rendered

    def test_the_prompt_has_no_placeholder_for_a_cv(self) -> None:
        """A shape guard, like T16.2's. The day somebody adds one and splices
        the CV in, every other test here still passes — the CV would be in the
        prompt *and* in the message."""
        # The prompt in use, not the first one: a guard pinned to v1 kept
        # passing after v3 grew a placeholder of its own.
        prompt = load_prompt(PROMPT_NAME, PROMPT_VERSION)

        assert "{{cv" not in prompt.text
        rendered = render(prompt.text, [requirement("AWS")])
        assert "{{" not in rendered

    def test_present_is_measured_to_today(self) -> None:
        """Without a date, "March 2020 - present" has no end, and the model
        hedged on CVs whose dates plainly added up — one run in seven, on the
        evaluation's `pass-experience-only-from-dates`."""
        prompt = load_prompt(PROMPT_NAME, PROMPT_VERSION)

        rendered = render(prompt.text, [requirement("5 years")], today=date(2026, 9, 24))

        assert "today, 2026-09-24" in rendered
