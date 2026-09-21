"""The verification link's token: signed, stateless, and expiring.

No table, by design (D4). A verification token is used once, within a day, by
somebody who already has the account — none of which is worth a row, a write on
every signup and a sweep to clean up after. What makes that safe is that the
token carries nothing secret and proves nothing on its own: it is an HR's id
and an expiry, plus an HMAC that only this server can produce.

Hand-rolled rather than another dependency, because it is HMAC-SHA256 over a
string and one constant-time comparison. The parts that are easy to get wrong
are named below.
"""

import hmac
import time
from base64 import urlsafe_b64encode
from hashlib import sha256
from typing import NamedTuple
from uuid import UUID

# A day is long enough for somebody who signs up in the evening and reads their
# email in the morning, and short enough that a link left in an inbox is not a
# way into the account months later.
LIFETIME_SECONDS = 24 * 60 * 60

_SEPARATOR = "."


class Verification(NamedTuple):
    """The two settings a verification link is made of, carried together.

    Here rather than in `resource.py`, where a URL would otherwise belong: a
    service may not import upwards, and this is what the service is handed.
    """

    secret: str
    base_url: str

    def link_for(self, hr_user_id: UUID) -> str:
        """The link that goes in the email. It points at the **frontend**,
        which reads the token out of the query and posts it back."""
        return f"{self.base_url}/verify?token={issue(hr_user_id, self.secret)}"


def issue(hr_user_id: UUID, secret: str, *, now: int | None = None) -> str:
    """A token for this HR, good for `LIFETIME_SECONDS`.

    `now` is for tests, which cannot wait a day to watch one expire.
    """
    expires_at = (now if now is not None else int(time.time())) + LIFETIME_SECONDS
    payload = f"{hr_user_id}{_SEPARATOR}{expires_at}"
    return f"{payload}{_SEPARATOR}{_sign(payload, secret)}"


def verify(token: str, secret: str, *, now: int | None = None) -> UUID | None:
    """The HR this token is for, or `None` — unknown, tampered with or expired.

    One answer for every way of being invalid: the caller has nothing useful to
    do with the difference, and telling them which would help whoever is
    probing.
    """
    hr_user_id, _, rest = token.partition(_SEPARATOR)
    expires_at, _, signature = rest.partition(_SEPARATOR)
    if not signature:
        return None

    # Constant time, so the comparison cannot be turned into an oracle that
    # reveals the right signature one byte at a time.
    expected = _sign(f"{hr_user_id}{_SEPARATOR}{expires_at}", secret)
    if not hmac.compare_digest(expected, signature):
        return None

    # Only after the signature holds: an expiry that has not been authenticated
    # is just a number the sender chose.
    try:
        if int(expires_at) <= (now if now is not None else int(time.time())):
            return None
        return UUID(hr_user_id)
    except ValueError:
        return None


def _sign(payload: str, secret: str) -> str:
    digest = hmac.new(secret.encode(), payload.encode(), sha256).digest()
    # Unpadded base64url: the token travels in a URL, and `=` gets escaped,
    # re-escaped and eventually mangled by something along the way.
    return urlsafe_b64encode(digest).decode().rstrip("=")
