"""What one HR may spend on screening in an hour (T29.2).

Both of these cost money on a third party's meter, which is what separates them
from the rest of the API. The mechanism is `app/core/rate_limit.py`; what is
here is the policy, beside the feature it limits.

**Retry is the one that needed this.** The free allowance (D10) counts
`applications` rows, and a retry creates none — so before this, asking for the
same CV to be screened again was unbounded: not by the allowance, not by
anything. Uploading is already bounded by the allowance, and this is a bound on
the burst rather than on the total.
"""

from datetime import timedelta

from app.core.rate_limit import Limit

# A batch, not a CV: one request may carry a hundred (T14.1), and how many CVs
# an HR may send at all is the allowance's job rather than this one's. Twenty
# batches in an hour is far more than a person sorting a morning's applications
# does, and far less than a script is worth writing.
CV_UPLOAD = Limit(
    name="cv-upload",
    per_account=20,
    per_ip=60,
    window=timedelta(hours=1),
)

# Tighter, because every retry is a model call and buys nothing new when the
# answer was already good. Ten in an hour covers a bad afternoon — a provider
# outage that failed a batch, retried once it is over — and stops a loop.
SCREENING_RETRY = Limit(
    name="screening-retry",
    per_account=10,
    per_ip=30,
    window=timedelta(hours=1),
)

# One model call each, with the HR waiting on it. Thirty in an hour is more
# first calls than anybody books in an afternoon, with room to press
# "regenerate" on a few — and it stops a script from turning the button into a
# way to spend.
PRESCREEN_QUESTIONS = Limit(
    name="prescreen-questions",
    per_account=30,
    per_ip=90,
    window=timedelta(hours=1),
)
