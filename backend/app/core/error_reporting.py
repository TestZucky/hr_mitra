"""Where an unhandled error goes, and what is stripped off it first (T28.2).

The logs already carry every error this product raises on purpose. What they
cannot do is tell somebody that a crash is happening *now*, to a real person,
in a release that went out an hour ago, that is what an error tracker is for,
and it is the difference between finding out from a dashboard and finding out
from a customer.

**The danger is the report, not the error.** A stack frame in this product
holds the text of a CV, a candidate's email, a parsed name; a request carries a
session cookie. An error tracker's defaults are built to capture exactly those,
because for most products they are the context that makes a bug solvable. Here
they are somebody else's personal data leaving the country the database is in.
So this module is mostly subtraction:

- **local variables are never sent**, which is the single most important line
  here: `screen_application`'s frames hold a whole CV;
- request bodies are never sent, and headers and cookies are scrubbed;
- `send_default_pii` stays off, so no IP address and no user identity;
- what survives is scrubbed again by field name, using the same list the log
  formatter uses, so a key named `password` cannot be sensitive in one place
  and fine in the other.

**Nothing is sent unless a DSN is configured.** A tracker that reports from a
developer's laptop buries the reports that matter under ones that do not.
"""

import logging
import re

import sentry_sdk
from sentry_sdk.integrations.asyncio import AsyncioIntegration
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration
from sentry_sdk.types import Event, Hint

from app.core.config import Settings
from app.core.logs import SENSITIVE_KEY_PARTS
from app.core.queue import TryLater

logger = logging.getLogger(__name__)

# What this event is called in the log. Never reword one in use.
ERROR_REPORTING_READY = "error_reporting.ready"
ERROR_REPORTING_OFF = "error_reporting.off"

REDACTED = "[REDACTED]"

# Parts of a report that are somebody's data rather than a clue, and are
# removed whole rather than scrubbed key by key. `data` is a request body, for
# this API, a CV or a password.
DROPPED_REQUEST_KEYS = ("data", "cookies", "env", "query_string")

# A candidate's interview token in a path, `/interview/<token>` for the page and
# `/interviews/<token>/...` for the API. **The token is the candidate's only
# credential**, so a report must not carry one; the same pattern nginx masks in
# its access log (`frontend/nginx.conf`).
INTERVIEW_TOKEN = re.compile(r"(/interviews?/)[^/?#\s]+")


def init_error_reporting(settings: Settings) -> bool:
    """Wire up error reporting, or say plainly that there is none.

    Returns whether it was turned on, so a caller can log one line either way
    rather than leaving somebody to guess from silence.
    """
    # **Empty counts as unset**, not just `None`. A variable declared and blank
    # is the ordinary way a value goes missing, `SENTRY_DSN=` in a file, or a
    # compose default nobody set, and it arrives as `SecretStr('')`. The SDK
    # treats that as disabled and says nothing, so without this check the log
    # line below would claim error tracking is on while nothing is reported
    # anywhere. Found by reading the dev stack's own startup line.
    if settings.sentry_dsn is None or not settings.sentry_dsn.get_secret_value():
        logger.info(
            "no error tracking: unhandled errors will only be in the logs",
            extra={"event": ERROR_REPORTING_OFF},
        )
        return False

    sentry_sdk.init(
        dsn=settings.sentry_dsn.get_secret_value(),
        # The two things every report is grouped by: which environment it
        # happened in, and which deploy caused it.
        environment=settings.app_env,
        release=settings.git_sha,
        sample_rate=settings.sentry_sample_rate,
        # **Off, and the reason this module exists.** With it on, a report
        # carries the IP address, the session and whatever the SDK can work out
        # about who was signed in.
        send_default_pii=False,
        # **The important one.** A stack frame in the screening path holds the
        # text of a CV; in the auth path it holds a password. Sentry sends
        # frame locals by default because for most products that is the context
        # that solves the bug, here it is the leak.
        include_local_variables=False,
        max_request_body_size="never",
        # Errors only. Tracing samples normal requests, and a sampled request
        # carries its parameters, a different feature with a different privacy
        # question, and not this story's.
        traces_sample_rate=0.0,
        integrations=[
            StarletteIntegration(),
            FastApiIntegration(),
            # The worker and the queue run on asyncio tasks; without this an
            # error inside one is reported with no idea which task it came from.
            AsyncioIntegration(),
        ],
        before_send=scrub,
    )
    logger.info(
        "error tracking on",
        extra={
            "event": ERROR_REPORTING_READY,
            "environment": settings.app_env,
            "release": settings.git_sha,
        },
    )
    return True


def scrub(event: Event, hint: Hint) -> Event | None:
    """The last thing every report passes through before it leaves, or `None`
    for one that is not an error at all: a task's `TryLater`, which taskiq
    logs at ERROR on its way to the retry.

    A second line of defence behind the options above, and deliberately
    written as "remove what is not obviously safe" rather than "remove the
    things we thought of". The SDK's own scrubbing is good; this exists because
    the cost of it being wrong once, here, is a candidate's CV on somebody
    else's server.
    """
    exc_info = hint.get("exc_info")
    if exc_info and isinstance(exc_info[1], TryLater):
        return None

    request = event.get("request")
    if isinstance(request, dict):
        for key in DROPPED_REQUEST_KEYS:
            request.pop(key, None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {key: _kept(key, value) for key, value in headers.items()}
        url = request.get("url")
        if isinstance(url, str):
            request["url"] = masked(url)

    breadcrumbs = event.get("breadcrumbs")
    for crumb in breadcrumbs.get("values", []) if isinstance(breadcrumbs, dict) else []:
        data = crumb.get("data") if isinstance(crumb, dict) else None
        if isinstance(data, dict):
            crumb["data"] = {
                key: masked(value) if isinstance(value, str) else value
                for key, value in data.items()
            }

    for section in ("extra", "tags", "contexts"):
        values = event.get(section)
        if isinstance(values, dict):
            event[section] = {key: _kept(key, value) for key, value in values.items()}

    # Whoever it happened to is not part of the report. The trace id already in
    # the logs is how a report is tied back to a request, and it names nobody.
    event.pop("user", None)
    return event


def masked(url: str) -> str:
    """`url` with any interview token in it replaced by `***`."""
    return INTERVIEW_TOKEN.sub(r"\1***", url)


def _kept(key: str, value: object) -> object:
    """The same test the log formatter applies, imported rather than repeated:
    a field name cannot be sensitive in the logs and fine in a crash report."""
    if any(part in key.lower() for part in SENSITIVE_KEY_PARTS):
        return REDACTED
    return value
