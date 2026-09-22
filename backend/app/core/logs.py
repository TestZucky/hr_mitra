import json
import logging
import logging.config
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

# The default, and what the API logs as. The worker passes its own name to
# `configure_logging` — two processes now write to the same log stream, and a
# line that does not say which one wrote it is a line you cannot act on.
SERVICE_NAME = "hr-api"

# Set per request by RequestLoggingMiddleware; every log line written while it is set carries it.
trace_id_var: ContextVar[str | None] = ContextVar("trace_id", default=None)

# `color_message` is uvicorn's ANSI-coloured copy of `msg`.
_IGNORED_RECORD_FIELDS = frozenset(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "color_message",
}
# Also read by `error_reporting.scrub` (T28.2), so a field name cannot be
# sensitive in a log line and fine in a crash report.
SENSITIVE_KEY_PARTS = ("password", "secret", "token", "authorization", "cookie", "api_key")

# Field names that survive the check above despite matching it. Exact names,
# never substrings, and each one a number rather than a string: `input_tokens`
# is a count of tokens, not a token (T12.3), and a cost nobody can read is a
# cost nobody checks. Anything added here has to be as boring as these two.
_NOT_SENSITIVE_KEYS = frozenset({"input_tokens", "output_tokens"})


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Values passed as `extra={...}` become top-level fields."""

    def __init__(self, service: str = SERVICE_NAME) -> None:
        super().__init__()
        self._service = service

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname.lower(),
            "service": self._service,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if trace_id := trace_id_var.get():
            entry["traceId"] = trace_id
        for key, value in vars(record).items():
            if key not in _IGNORED_RECORD_FIELDS:
                entry[key] = _redact(key, value)
        if record.exc_info and record.exc_info[1] is not None:
            error = record.exc_info[1]
            entry["err"] = {
                "type": type(error).__name__,
                "message": str(error),
                "stack": self.formatException(record.exc_info),
            }
        return json.dumps(entry, default=str)


def _redact(key: str, value: object) -> object:
    # A safety net, not a licence: do not pass secrets or personal data to the logger.
    if key in _NOT_SENSITIVE_KEYS:
        return value
    if any(part in key.lower() for part in SENSITIVE_KEY_PARTS):
        return "[REDACTED]"
    return value


def configure_logging(level: str, service: str = SERVICE_NAME) -> None:
    """`service` names the process in every line. It defaults to the API, which
    is what the seed, the reset and the tests are."""
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            # dictConfig passes any other key here to the callable as a keyword.
            "formatters": {"json": {"()": JsonFormatter, "service": service}},
            "handlers": {
                "stdout": {
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stdout",
                    "formatter": "json",
                }
            },
            "root": {"level": level, "handlers": ["stdout"]},
            # Uvicorn installs its own plain-text handlers; route its logs through ours instead.
            "loggers": {"uvicorn": {"handlers": [], "propagate": True}},
        }
    )
    # RequestLoggingMiddleware writes the access line.
    logging.getLogger("uvicorn.access").disabled = True
    # The HTTP client under the OpenAI SDK writes one INFO line per request
    # (T12.2). It is the outbound twin of the access line above: a second
    # account of a call this application already reports on, in a format
    # nothing here chose. What is worth knowing about a model call — how long,
    # how many tokens, what it cost — is logged by the client itself.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
