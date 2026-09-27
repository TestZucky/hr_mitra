"""How often one HR may send a candidate a new interview link (D21).

A resend is an email from our domain to an address taken from a CV the HR
uploaded, carrying the job title and company the HR typed. Without a bound it
is a way to send anybody a branded email in a loop. A real reason to resend, a
lost email or a link that ran out, comes once or twice per candidate, so this
is far above honest use and far below a spam run.
"""

from datetime import timedelta

from app.core.rate_limit import Limit

INTERVIEW_RESEND = Limit(
    name="interview-resend",
    per_account=20,
    per_ip=60,
    window=timedelta(hours=1),
)
