"""How often one HR's candidates may be sent links and start calls (D21).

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

# A start mints a paid realtime session. A link allows a few; this bounds a
# day's across every link one HR has sent, so no number of links or addresses
# turns into an unbounded bill. Per IP is left to the page's own limit.
INTERVIEW_START = Limit(
    name="interview-start-hr",
    per_account=100,
    per_ip=100,
    window=timedelta(days=1),
)
