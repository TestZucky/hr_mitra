"""What one HR may upload to their openings in an hour (T29.2).

A job description is read by a model to extract its requirements (T13), so it
spends on the same meter a CV does — and unlike a CV it is not counted against
the free allowance, because the allowance is per resume (D10). `PUT` means
replacing the document repeatedly is a legitimate thing to do while getting an
opening right, so this is deliberately loose: it bounds a loop, not an
afternoon's editing.
"""

from datetime import timedelta

from app.core.rate_limit import Limit

JD_UPLOAD = Limit(
    name="jd-upload",
    per_account=30,
    per_ip=90,
    window=timedelta(hours=1),
)
