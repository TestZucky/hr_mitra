"""Facts about the request itself, for the features that need them.

Here rather than in a feature since T08.1b, when `jobs` became the second
caller: `auth` counts sign-in attempts against an address, and `jobs` records
one against the row it writes.
"""

from fastapi import Request


def client_ip(request: Request) -> str:
    """The address a request came from.

    The peer address, **not** `X-Forwarded-For`: that header is whatever the
    client typed, and a rate-limit key the caller chooses is no limit at all.

    Nothing runs behind a proxy yet. When something does (T27.3), this is the
    one place to revisit — every request would otherwise arrive from the same
    front end and share one bucket — and it needs that proxy's own header
    rules, not a guess made here in advance.
    """
    return request.client.host if request.client else "unknown"
