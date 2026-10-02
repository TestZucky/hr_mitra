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

# --- The CV score, 0 to 100 (2026-10-02, `cv_screenings.rubric`) -------------

# The rubric's name, saved with every screening scored by it, so a change to
# the weights below never rewrites what an old score meant.
CV_RUBRIC = "cv-v1"

# Points out of 100 for each part of the CV score. A part the opening does not
# ask about (no domain, no nice-to-haves) gives its points to the rest, in
# proportion, so no candidate loses points for something the JD never asked.
CV_WEIGHTS = {
    "must_have_skills": 35,
    "relevant_experience": 25,
    "role_match": 15,
    "nice_to_have_skills": 10,
    "domain": 5,
    "education_certifications": 5,
    "achievements_projects": 5,
}

# Must-have skills are must-haves: a CV showing less than this share of the
# must-have points is never passed by the bar, however high the rest scored
# it; the HR decides (REVIEW). Measured 2026-10-02: a Java developer with
# strong experience and achievements scored 63 for a Python role.
MUST_HAVE_GATE = 60

# Which opening a CV sent with no opening fits best (T35.1): a must-have it
# shows counts twice a nice-to-have one. Picks the opening, never the score.
REQUIRED_WEIGHT = 2
PREFERRED_WEIGHT = 1

# What one requirement earns: shown with a quote, unclear from the CV, or not
# there. "Cannot tell" earns half, so a thin CV does not read as a failing one.
CREDIT = {"MATCHED": 1.0, "UNCERTAIN": 0.5, "MISSING": 0.0}

# --- The AI phone screen (D21) ------------------------------------------------

# The rubric's name, saved with every interview link scored by it.
INTERVIEW_RUBRIC = "interview-v1"

# Points out of 100 for each question of the call, as the product owner set
# them (2026-10-02, second pass). The reason for switching, the notice period
# and the CTC carry a little: an HR needs all three answered, so a clear answer
# earns its points, but how short the notice or how low the ask never ranks a
# candidate (the marker scores whether it was answered clearly, and an
# opening's notice limit is a flag). The candidate's own questions at the end
# are not scored. Questions the call never reached give their points to the
# ones it did. Saved with each link, so a change here never rescores one.
INTERVIEW_WEIGHTS = {
    "current_role": 15,
    "recent_project": 15,
    "must_have_1": 15,
    "must_have_2": 15,
    "must_have_3": 10,
    "scenario": 15,
    "interest": 5,
    "notice_period": 5,
    "ctc": 5,
}

# Each answer is marked 0 to 10 and the marks are averaged. A call passes at
# an average of PASS_AT_BAR_ZERO + bar / BAR_POINTS_PER_MARK, and is rejected
# under REJECT_GAP below that: at the default 60% bar, 7.0 and 4.0.
PASS_AT_BAR_ZERO = 4.0
BAR_POINTS_PER_MARK = 20
REJECT_GAP = 3.0
