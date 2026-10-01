"""The decision itself, and it is code (T17.3).

Three layers meet here: what the rules settled (T17.1), what the model resolved
(T17.2), and this, which turns both into PASS, REJECT or REVIEW. **The policy
is code and not a prompt**, so the same inputs always produce the same verdict,
a change to it is a diff somebody reviewed, and no amount of text in a CV can
argue with it.

The rules it encodes, in the order they are applied:

1. **A hard rule clearly failed → REJECT.** Only the rule layer can produce
   that, and only from arithmetic: an opening asking for four years against a
   CV showing two. A model's opinion that something is missing never rejects
   anybody.
2. **Every required item matched → PASS.**
3. **Anything else → REVIEW.**

**Preferred items never decide anything.** They appear as missing or uncertain
so the HR can see them, and that is all, which is what makes the TDD's own
example a PASS with AWS missing.

**The match % is worked out here too, after the verdict and from the same
outcomes** (T39.1, D17), so it can be checked against the lists on the page and
cannot move the decision stored here: nothing that decides reads it.

**What the HR is shown is that decision against their bar** (D23,
`against_bar` at the bottom): the % decides PASS, REVIEW or REJECT, except that
a REJECT from a failed rule stands. It is worked out when a list is read, never
stored, so the bar can move without screening anybody again.

When in doubt the answer is REVIEW, and the shape of this module is what makes
that true rather than aspirational: `PASS` needs every required item positively
matched *with evidence*, and everything that is not a match or a proven
shortfall falls through to a person.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from app.core.scoring import CREDIT, MUST_HAVE_GATE, PREFERRED_WEIGHT, REQUIRED_WEIGHT, REVIEW_BAND
from app.features.cv_screenings.matching import MatchVerdict, Resolved
from app.features.cv_screenings.model import ScreeningDecision
from app.features.cv_screenings.rules import Checked, Verdict

REQUIRED = "REQUIRED"

# D17. A required item weighs twice a preferred one, and an item the CV leaves
# unsettled earns half: "cannot tell" is not "does not have", and scoring it
# as nothing would make a thin CV read as a failing one, the mistake T17
# exists to avoid, in a number instead of a verdict.
# D23 (2026-09-26): **the HR's bar decides what the list says**, not only what
# it shows. At or above it is PASS; up to this many points under it is REVIEW,
# the grey area a person decides; further under is REJECT. The one thing the %
# cannot overrule is a failed hard rule, a REJECT from arithmetic, like two
# years against a minimum of four, stays a REJECT at any %.
# The numbers themselves live in `app/core/scoring.py`, with every other
# number that decides a score.


@dataclass(frozen=True, slots=True)
class Item:
    """One requirement as it is stored and shown.

    `{label, evidence}` because that is what the card renders (T14.5) and what
    the column holds. `evidence` is the quote behind a match and `None`
    otherwise, a missing item has nothing to point at, which is what makes it
    missing.
    """

    label: str
    evidence: str | None

    def stored(self) -> dict[str, Any]:
        return {"label": self.label, "evidence": self.evidence}


@dataclass(frozen=True, slots=True)
class Outcome:
    """What both layers together made of one requirement."""

    requirement: dict[str, Any]
    verdict: MatchVerdict
    evidence: str | None
    # Set only by the rule layer, and only where arithmetic settled it. **This
    # is the single thing that can reject a candidate**, so it is carried
    # explicitly rather than inferred from `verdict`, a model saying MISSING
    # produces the same verdict and must not have the same consequence.
    failed_a_rule: bool = False

    @property
    def label(self) -> str:
        label = self.requirement.get("label")
        return label if isinstance(label, str) else ""

    @property
    def required(self) -> bool:
        return str(self.requirement.get("necessity", REQUIRED)) == REQUIRED


@dataclass(frozen=True, slots=True)
class Decision:
    """What was decided, the evidence for it, and the sentence the HR reads."""

    decision: ScreeningDecision
    matched: list[Item]
    missing: list[Item]
    uncertain: list[Item]
    reason: str
    # `None` when there were no requirements to score against.
    match_percent: int | None = None
    # The score part by part (`rubric.breakdown`), its total the match %.
    breakdown: dict[str, Any] | None = None


def combine(checked: list[Checked], answered: list[Resolved]) -> list[Outcome]:
    """Fold the model's answers into the rules' own, in the opening's order.

    `answered` is the model's answer about every requirement, aligned with
    `checked` (`matching.answered`). **The rules go first and are not
    revisited**: what arithmetic settled is not a thing to ask an opinion
    about, so an answer is only read for an item the rules left `UNKNOWN`,
    and an item with no answer stays uncertain.
    """
    outcomes: list[Outcome] = []
    for position, item in enumerate(checked):
        if item.verdict == Verdict.MET:
            outcomes.append(Outcome(item.requirement, MatchVerdict.MATCHED, item.evidence))
        elif item.verdict == Verdict.NOT_MET:
            outcomes.append(
                Outcome(item.requirement, MatchVerdict.MISSING, item.evidence, failed_a_rule=True)
            )
        else:
            answer = answered[position] if position < len(answered) else None
            outcomes.append(
                Outcome(item.requirement, MatchVerdict.UNCERTAIN, None)
                if answer is None
                else Outcome(item.requirement, answer.verdict, answer.evidence)
            )
    return outcomes


def decide(outcomes: list[Outcome], parsed: dict[str, Any] | None = None) -> Decision:
    """The verdict, then the % beside it, in that order, so the % cannot be
    an input to the verdict."""
    verdict = _verdict(outcomes, parsed)
    return replace(verdict, match_percent=match_percent(outcomes))


def match_percent(outcomes: list[Outcome]) -> int | None:
    """How much of what the opening asks for this CV showed, 0 to 100 (D17).

    A failed rule is MISSING here like any other absence: the % says how much
    was found, and the verdict says what that means. `None` for an opening
    with no requirements, where a % of nothing would be a number about nothing.
    """
    total = sum(_weight(item) for item in outcomes)
    if not total:
        return None
    earned = sum(_weight(item) * CREDIT[item.verdict] for item in outcomes)
    # Halves round up, as a person checking the sum would: 62.5 is 63, where
    # `round()` would give the even 62.
    return int(100 * earned / total + 0.5)


def _weight(outcome: Outcome) -> int:
    return REQUIRED_WEIGHT if outcome.required else PREFERRED_WEIGHT


def _verdict(outcomes: list[Outcome], parsed: dict[str, Any] | None = None) -> Decision:
    """PASS, REJECT or REVIEW, and the sentence that explains it.

    `parsed` is read only to write a better reason, the candidate's own years,
    so a rejection says "2.1 years against a minimum of 4" rather than "does
    not meet the experience requirement". It never changes the verdict.
    """
    matched = [
        Item(item.label, item.evidence) for item in outcomes if _is(item, MatchVerdict.MATCHED)
    ]
    missing = [Item(item.label, None) for item in outcomes if _is(item, MatchVerdict.MISSING)]
    uncertain = [Item(item.label, None) for item in outcomes if _is(item, MatchVerdict.UNCERTAIN)]

    failures = [item for item in outcomes if item.failed_a_rule and item.required]
    if failures:
        return Decision(
            ScreeningDecision.REJECT, matched, missing, uncertain, _rejection(failures, parsed)
        )

    required = [item for item in outcomes if item.required]
    if not required:
        # An opening that asks for nothing screens nobody. Rubber-stamping
        # every CV as a PASS would be technically consistent and useless, the
        # honest answer is that there was nothing to screen against.
        return Decision(
            ScreeningDecision.REVIEW,
            matched,
            missing,
            uncertain,
            "This opening does not list any requirements, so there is nothing to screen this "
            "CV against. Read it yourself, or write the requirements and screen again.",
        )

    unsettled = [item for item in required if item.verdict != MatchVerdict.MATCHED]
    if not unsettled:
        return Decision(ScreeningDecision.PASS, matched, missing, uncertain, _acceptance(missing))

    return Decision(ScreeningDecision.REVIEW, matched, missing, uncertain, _review(unsettled))


def _is(outcome: Outcome, verdict: MatchVerdict) -> bool:
    return outcome.verdict == verdict


def _rejection(failures: list[Outcome], parsed: dict[str, Any] | None) -> str:
    """Why this candidate was turned down, specifically.

    Specific on purpose: "does not meet the requirements" is a sentence an HR
    cannot check and a candidate cannot be told. Every rejection this product
    makes is arithmetic, so the arithmetic is what it says.
    """
    sentences = [_shortfall(item, parsed) for item in failures]
    return " ".join(sentences)


def _shortfall(failure: Outcome, parsed: dict[str, Any] | None) -> str:
    minimum = failure.requirement.get("minimum_years")
    years = _years(parsed)
    if isinstance(minimum, int | float) and years is not None:
        return (
            f"The CV shows {years:g} years of experience. "
            f"This opening asks for a minimum of {minimum:g}."
        )
    return f"The CV does not meet this opening's requirement for {failure.label}."


def _years(parsed: dict[str, Any] | None) -> float | None:
    experience = (parsed or {}).get("total_experience")
    if isinstance(experience, dict) and isinstance(experience.get("years"), int | float):
        return float(experience["years"])
    return None


def _acceptance(missing: list[Item]) -> str:
    settled = (
        "Every requirement this opening treats as necessary is met, with evidence from the CV."
    )
    if not missing:
        return settled
    # Named rather than counted: the HR is about to phone this person, and
    # "AWS is preferred and not shown" is something to ask them about.
    labels = ", ".join(item.label for item in missing)
    return f"{settled} Not shown, and preferred rather than necessary: {labels}."


def _review(unsettled: list[Outcome]) -> str:
    """What a person has to look at, named.

    A REVIEW that says "needs review" wastes the whole minute it costs. This
    says which requirements are open, so the HR knows what to look for before
    they open the CV.
    """
    absent = [item.label for item in unsettled if item.verdict == MatchVerdict.MISSING]
    unclear = [item.label for item in unsettled if item.verdict == MatchVerdict.UNCERTAIN]

    parts = []
    if absent:
        parts.append(f"the CV does not show {_list(absent)}")
    if unclear:
        parts.append(f"the CV does not settle {_list(unclear)}")
    return f"A person should decide this one: {'; and '.join(parts)}."


def _list(labels: list[str]) -> str:
    if len(labels) == 1:
        return labels[0]
    return f"{', '.join(labels[:-1])} or {labels[-1]}"


def against_bar(
    decision: str, match_percent: int | None, bar: int | None, must_have_percent: int | None = None
) -> ScreeningDecision:
    """What a screening stands as against its opening's bar (D23).

    `decision` is what this module decided when the CV was screened; the bar is
    read now, so moving it re-labels every candidate at once and screens nobody
    again. With no % (an opening with no requirements, a screening from before
    T39) or no bar (a CV in no opening) there is nothing to compare, and the
    screening's own decision stands. `cv_screenings.repository.standing` is the
    same rule in SQL, for the lists that filter and count by it.
    """
    if decision == ScreeningDecision.REJECT:
        return ScreeningDecision.REJECT
    if match_percent is None or bar is None:
        return ScreeningDecision(decision)
    if match_percent >= bar:
        # Must-haves are must-haves (2026-10-02): too few shown, and the
        # bar is not enough to pass on.
        if must_have_percent is not None and must_have_percent < MUST_HAVE_GATE:
            return ScreeningDecision.REVIEW
        return ScreeningDecision.PASS
    if match_percent >= bar - REVIEW_BAND:
        return ScreeningDecision.REVIEW
    return ScreeningDecision.REJECT


def reason_against_bar(
    *,
    decision: str,
    reason: str,
    match_percent: int | None,
    bar: int | None,
    missing: Sequence[dict[str, Any]],
    uncertain: Sequence[dict[str, Any]],
    must_have_percent: int | None = None,
) -> str:
    """The sentence behind `against_bar`'s answer.

    A failed rule keeps the rule's own sentence, which says exactly what failed;
    so does a screening with nothing to compare. Otherwise the verdict is the
    bar's, so the sentence is too, with what the CV did not show, which is what
    a person deciding a REVIEW needs to look for.
    """
    verdict = against_bar(decision, match_percent, bar, must_have_percent)
    if decision == ScreeningDecision.REJECT or match_percent is None or bar is None:
        return reason

    if verdict == ScreeningDecision.PASS:
        said = f"{match_percent}% match, at or above your {bar}% bar."
    elif match_percent >= bar:
        said = (
            f"{match_percent}% match, at or above your {bar}% bar, but only "
            f"{must_have_percent}% of the must-have skills were shown, so it is yours to decide."
        )
    elif verdict == ScreeningDecision.REVIEW:
        said = (
            f"{match_percent}% match, within {REVIEW_BAND} points under your {bar}% bar, "
            "so it is yours to decide."
        )
    else:
        return f"{match_percent}% match, more than {REVIEW_BAND} points under your {bar}% bar."

    gaps = [
        f"not shown: {_few(missing)}" if missing else "",
        f"unclear: {_few(uncertain)}" if uncertain else "",
    ]
    written = "; ".join(gap for gap in gaps if gap)
    return f"{said} {written[0].upper()}{written[1:]}." if written else said


def _few(items: Sequence[dict[str, Any]], shown: int = 3) -> str:
    """The first few labels, and how many more, a list row has one line."""
    labels = [str(item.get("label", "")) for item in items if item.get("label")]
    if len(labels) <= shown:
        return ", ".join(labels)
    return f"{', '.join(labels[:shown])} and {len(labels) - shown} more"
