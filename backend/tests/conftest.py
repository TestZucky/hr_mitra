import io
import json
import logging
from typing import Any

from app.core.logs import JsonFormatter


def capture_logs() -> io.StringIO:
    """Points the handler that `create_app` configured at a buffer instead of stdout."""
    handler = next(
        handler
        for handler in logging.getLogger().handlers
        if isinstance(handler, logging.StreamHandler)
        and isinstance(handler.formatter, JsonFormatter)
    )
    buffer = io.StringIO()
    handler.setStream(buffer)
    return buffer


def log_lines(log_output: io.StringIO) -> list[dict[str, Any]]:
    lines = [json.loads(line) for line in log_output.getvalue().splitlines()]
    return [line for line in lines if line["logger"] != "httpx"]  # the test client's own logs
