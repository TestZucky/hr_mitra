"""Refusing a request that is too big — before the application reads any of it.

**This cannot be a dependency.** FastAPI reads and parses the body *first* and
solves dependencies afterwards, so a size check written as one runs after the
thing it is meant to prevent: the multipart parser has already spooled a
gigabyte to disk by the time it says no. The ASGI layer is the only place where
"before the body is read" is true, which is why this is a middleware.

One cap for every endpoint rather than a limit per route. No JSON request this
API takes comes close to it, uploads are the only thing that could, and
`security.md` asks for a request body cap whether or not a route accepts files.
A route that needs a *smaller* limit than this — a paste box, say — enforces it
on its own field, where the error can name the field.

The cap is a constant, not a setting: it does not differ between dev and prod,
and every environment should refuse the same request.
"""

import logging
from http import HTTPStatus

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.error_handlers import problem_response

logger = logging.getLogger(__name__)

# Sized by the largest request this API accepts, which is a bulk CV upload
# (T14.1): a hundred files at five megabytes each would be five hundred, so the
# honest bound is not that product but what a real batch weighs — a hundred CVs
# averaging half a megabyte. A batch above this is refused whole, with the limit
# in the message, and the HR sends it in two halves.
#
# It is the *outer* bound and not the only one. `applications` caps the file
# count and each file's size separately, where the answer can name the file
# rather than the request; this is what stops the body being read at all.
MAX_REQUEST_BYTES = 50 * 1024 * 1024

# The methods this API accepts a body on. A request that carries one has to say
# how long it is, so that the answer is known before a byte is read.
BODY_METHODS = frozenset({"POST", "PUT", "PATCH"})

# Distinguishes "no Content-Length" from "a Content-Length that is nonsense":
# the first is a chunked request, the second is a client to argue with. A real
# length is never negative, so no valid header can collide with this.
MALFORMED_LENGTH = -1


class RequestSizeLimitMiddleware:
    """Rejects an oversized request from the `Content-Length` it declares.

    Sits inside `UnhandledErrorMiddleware` and `RequestLoggingMiddleware`, so a
    rejection still carries a trace ID and still gets an access-log line — and a
    mistake in here becomes a clean 500 rather than a dropped connection.

    Runs before routing, deliberately: a body is expensive to receive whether or
    not the path it names exists.
    """

    def __init__(self, app: ASGIApp, *, max_bytes: int = MAX_REQUEST_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        refusal = self._refusal(scope)
        if refusal is None:
            await self.app(scope, receive, send)
            return

        status, code, detail = refusal
        logger.info(
            "request refused unread",
            extra={"event": "http.request_refused", "status": int(status), "code": code},
        )
        response = problem_response(
            status=status,
            code=code,
            title=status.phrase,
            detail=detail,
            instance=scope["path"],
        )
        # `receive` is passed along but never called: the point is that the body
        # is left on the socket rather than read into this process.
        await response(scope, receive, send)

    def _refusal(self, scope: Scope) -> tuple[HTTPStatus, str, str] | None:
        """Why this request will not be read, or `None` to let it through."""
        declared = _content_length(scope)

        if declared == MALFORMED_LENGTH:
            return (
                HTTPStatus.BAD_REQUEST,
                "INVALID_CONTENT_LENGTH",
                "Content-Length must be a whole number of bytes.",
            )

        if declared is None:
            # Nothing in V1 sends a chunked body, and counting one as it
            # arrives is a different and much larger piece of work — the app is
            # already awaiting the bytes by the time the count is exceeded.
            # Refusing is the answer that keeps the promise this module makes.
            if scope["method"] in BODY_METHODS:
                return (
                    HTTPStatus.LENGTH_REQUIRED,
                    "LENGTH_REQUIRED",
                    "Send Content-Length; a request of unknown size is not accepted.",
                )
            return None

        if declared > self.max_bytes:
            # The limit is in the message: a client that gets this back should
            # not have to guess how much smaller to make the next attempt.
            return (
                HTTPStatus.CONTENT_TOO_LARGE,
                "REQUEST_TOO_LARGE",
                f"The request is larger than the {self.max_bytes} byte limit.",
            )
        return None


def _content_length(scope: Scope) -> int | None:
    for name, value in scope["headers"]:
        if name == b"content-length":
            try:
                length = int(value)
            except ValueError:
                return MALFORMED_LENGTH
            # A negative length is as malformed as a word would be.
            return length if length >= 0 else MALFORMED_LENGTH
    return None
