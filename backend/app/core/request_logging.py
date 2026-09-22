import logging
import re
import time
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.health import HEALTH_PATH_PREFIX
from app.core.logs import trace_id_var
from app.core.metrics import record_request

logger = logging.getLogger(__name__)

TRACE_ID_HEADER = "X-Trace-Id"

# W3C Trace Context: version-traceid-parentid-flags. An all-zero trace ID is invalid.
_TRACEPARENT = re.compile(r"^[0-9a-f]{2}-(?!0{32})([0-9a-f]{32})-[0-9a-f]{16}-[0-9a-f]{2}$")


def _incoming_trace_id(scope: Scope) -> str | None:
    match = _TRACEPARENT.match(Headers(scope=scope).get("traceparent", ""))
    return match.group(1) if match else None


class RequestLoggingMiddleware:
    """Gives every request a trace ID, writes one access-log line, and counts it.

    Only the method, route template, status and duration are logged — never the
    query string, headers or bodies, which is where secrets and personal data live.

    **The metric is taken from the same clock as the line** (T28.1), rather than
    from a second middleware with its own idea of when a request started: two
    numbers that disagree about the same request are worse than one.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        trace_id = _incoming_trace_id(scope) or uuid4().hex
        token = trace_id_var.set(trace_id)
        status = 500  # what the client gets if the app raises before responding
        started = time.perf_counter()

        async def send_with_trace_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[TRACE_ID_HEADER] = trace_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_trace_id)
        finally:
            # Probes hit the health endpoints every few seconds; their failures are logged there.
            if not scope["path"].startswith(f"{HEALTH_PATH_PREFIX}/"):
                route = scope.get("route")
                seconds = time.perf_counter() - started
                logger.info(
                    "request completed",
                    extra={
                        "event": "http.request",
                        "method": scope["method"],
                        "route": route.path if route else None,
                        "status": status,
                        "durationMs": round(seconds * 1000, 1),
                    },
                )
                # The *template*, never `scope["path"]`: a uuid in a label is a
                # new time series per row (T28.1).
                record_request(scope["method"], route.path if route else None, status, seconds)
            trace_id_var.reset(token)
