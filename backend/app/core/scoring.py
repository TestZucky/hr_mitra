"""Every number that decides a score, in one place (2026-10-02).

The CV score, the AI phone screen's cut-offs and the HR's bar all read their
numbers from here, so a weight is changed in this file and nowhere else. Only
numbers live here; the rules that use them stay with their features
(`cv_screenings.policy`, `interviews.assessment`).

The browser repeats two of these to explain them on screen (the review band
and the phone screen's pass mark, `frontend/src/features/jobs/components/`);
change them there too.
"""

# --- The HR's bar ------------------------------------------------------------

# The match % an opening starts with, until the HR moves it (T39.2, D17).
DEFAULT_BAR = 60

# Up to this many points under the bar, a candidate is the HR's to decide
# (REVIEW); further under is REJECT (D23).
REVIEW_BAND = 5

# --- The CV score, 0 to 100 (D17) --------------------------------------------

# A must-have requirement counts twice a nice-to-have one.
REQUIRED_WEIGHT = 2
PREFERRED_WEIGHT = 1

# What one requirement earns: shown with a quote, unclear from the CV, or not
# there. "Cannot tell" earns half, so a thin CV does not read as a failing one.
CREDIT = {"MATCHED": 1.0, "UNCERTAIN": 0.5, "MISSING": 0.0}

# --- The AI phone screen (D21) ------------------------------------------------

# Each answer is marked 0 to 10 and the marks are averaged. A call passes at
# an average of PASS_AT_BAR_ZERO + bar / BAR_POINTS_PER_MARK, and is rejected
# under REJECT_GAP below that: at the default 60% bar, 7.0 and 4.0.
PASS_AT_BAR_ZERO = 4.0
BAR_POINTS_PER_MARK = 20
REJECT_GAP = 3.0
