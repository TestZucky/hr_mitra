"""What every response tells the browser it may not do (T29.1a).

The API returns JSON, never a document — so the interesting question is not
what it should be allowed to load but what happens when a browser decides to
render one of its responses anyway. `default-src 'none'` is the answer: a JSON
body opened in a tab, or a content-type a proxy rewrote, cannot fetch a script,
embed a frame or submit a form.

**Outermost of all the middleware**, so the headers are on the responses this
application did not route: a 413 refused unread, a 500 from the error handler,
a CORS preflight. An error page is exactly where the protection is worth having
and exactly where a per-route implementation would not reach.

The frontend has its own headers in `frontend/nginx.conf`, and its own policy,
because it *is* a document and has to load scripts and fonts to work at all.
Neither of these two configures the other; they are separate origins serving
different things.
"""

import logging

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

# What a browser may load on behalf of this API: nothing, from anywhere.
#
# `frame-ancestors 'none'` is what stops the API being framed — it supersedes
# `X-Frame-Options` in every browser that implements CSP, which is every
# browser this product supports. `base-uri` and `form-action` are here because
# `default-src` does not cover them, so leaving them out would leave a rendered
# response able to retarget a relative URL or post somewhere.
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)

# A year, which is the shortest max-age the preload lists accept and long
# enough that a returning browser is never given the chance to try HTTP.
# **No `preload`**: that is a submission to a list baked into browsers and
# removing it takes months, so it is a decision for whoever owns the domain
# rather than a default shipped in a middleware.
STRICT_TRANSPORT_SECURITY = "max-age=31536000; includeSubDomains"

# Features this API will never use, denied so that a response rendered as a
# document cannot ask for them. An empty allow-list denies the feature to the
# page and to anything it embeds.
PERMISSIONS_POLICY = (
    "accelerometer=(), camera=(), display-capture=(), geolocation=(), "
    "microphone=(), payment=(), usb=()"
)

HEADERS = {
    # Content types are honoured as sent. Without this a browser may sniff a
    # JSON error body as HTML and run what it finds in it.
    "X-Content-Type-Options": "nosniff",
    # Nothing about an API URL should reach a third party — the path alone can
    # name a job or an application.
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": PERMISSIONS_POLICY,
}


class SecurityHeadersMiddleware:
    """Adds the response headers that are the same for every endpoint.

    Never overwrites a header a response already set. Nothing in this API sets
    one of these today, and the rule matters for the one that eventually does:
    a route with a reason to differ should win over a default applied to
    everything.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        hsts: bool,
        unpoliced_paths: frozenset[str] = frozenset(),
    ) -> None:
        self.app = app
        self.hsts = hsts
        # Paths that get every header except the CSP. One caller, one purpose:
        # Swagger UI loads its script and stylesheet from a CDN, so
        # `default-src 'none'` would serve it as a blank page. `create_app`
        # passes these **only when the docs are enabled**, so in prod — where
        # the docs are refused outright — the exception does not exist at all
        # rather than sitting unused behind a path that 404s.
        self.unpoliced_paths = unpoliced_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        policed = not any(scope["path"].startswith(path) for path in self.unpoliced_paths)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in HEADERS.items():
                    headers.setdefault(name, value)
                if policed:
                    headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
                if self.hsts:
                    headers.setdefault("Strict-Transport-Security", STRICT_TRANSPORT_SECURITY)
            await send(message)

        await self.app(scope, receive, send_with_headers)
