"""The numbers in `app/core/scoring.py` keep the scores they always gave.

Moved there on 2026-10-02 so they can be read and changed in one place; these
pin them, so a slip in that file is a failing test, not a silent rescore.
"""

from app.core import scoring
from app.features.cv_screenings import policy
from app.features.interviews import assessment


def test_the_bar_and_its_band() -> None:
    assert (scoring.DEFAULT_BAR, scoring.REVIEW_BAND) == (60, 5)


def test_a_must_have_counts_twice_and_unclear_earns_half() -> None:
    assert (scoring.REQUIRED_WEIGHT, scoring.PREFERRED_WEIGHT) == (2, 1)
    assert scoring.CREDIT == {"MATCHED": 1.0, "UNCERTAIN": 0.5, "MISSING": 0.0}
    assert set(scoring.CREDIT) == {verdict.value for verdict in policy.MatchVerdict}


def test_each_rubric_adds_up_to_a_hundred() -> None:
    assert sum(scoring.CV_WEIGHTS.values()) == 100
    assert sum(scoring.INTERVIEW_WEIGHTS.values()) == 100


def test_the_phone_screen_cutoffs_at_the_default_bar() -> None:
    assert assessment.Cutoffs(pass_average=7.0, fail_average=4.0) == assessment.DEFAULT_CUTOFFS
