"""Facts about the request itself, for the features that need them.

Here rather than in a feature since T08.1b, when `jobs` became the second
caller: `auth` counts sign-in attempts against an address, and `jobs` records
one against the row it writes.
"""

from ipaddress import ip_address, ip_network

from fastapi import Request

from app.core.config import Settings

# What a proxy in front of this service puts the real client's address in. One
# header, not the `X-Forwarded-For` list: nginx **overwrites** this one on every
# request it forwards, so a value a caller sent cannot survive the hop — where
# `X-Forwarded-For` is appended to, and untangling which entry is trustworthy
# is a guess about a chain nobody here can see.
FORWARDED_FOR = "x-real-ip"

# What an address is called when there is not one. A connection over a Unix
# socket has no peer address, and neither does a test client.
UNKNOWN = "unknown"


def client_ip(request: Request) -> str:
    """The address a request came from, for rate limits and the audit trail.

    **The peer address unless a trusted proxy is in front.** `X-Real-IP` is
    whatever the client typed when it arrives straight from the internet, and a
    rate-limit key the caller chooses is no limit at all — so it is read only
    when the peer is an address `TRUSTED_PROXY_CIDRS` names, which is the one
    thing a caller cannot spoof.

    Unset — the default, and every environment until one puts a proxy in front
    — means no header is ever believed, which is what this did before D11.
    """
    peer = request.client.host if request.client else UNKNOWN
    settings: Settings | None = getattr(request.app.state, "settings", None)
    if settings is None or not settings.trusted_proxy_cidrs:
        return peer

    if not _is_trusted(peer, settings.trusted_proxy_cidrs):
        return peer

    forwarded = request.headers.get(FORWARDED_FOR, "").strip()
    return forwarded or peer


def _is_trusted(peer: str, cidrs: list[str]) -> bool:
    """Whether this hop is one the deployment put there.

    A bad address is not trusted rather than an error: the question being
    answered is "may this header be believed", and "I cannot tell" is a no.
    """
    try:
        address = ip_address(peer)
    except ValueError:
        return False
    return any(address in ip_network(cidr) for cidr in cidrs)
