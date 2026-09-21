import json
import logging
import sys

from app.core.logs import JsonFormatter


def test_sensitive_fields_are_redacted_and_errors_keep_their_stack() -> None:
    try:
        raise ValueError("bad thing")
    except ValueError:
        record = logging.LogRecord(
            "tests", logging.ERROR, __file__, 1, "job failed", None, sys.exc_info()
        )
    record.jobId = "j_812"
    record.apiToken = "sk-live-123"

    entry = json.loads(JsonFormatter().format(record))

    assert entry["level"] == "error"
    assert entry["msg"] == "job failed"
    assert entry["jobId"] == "j_812"
    assert entry["apiToken"] == "[REDACTED]"
    assert entry["err"]["type"] == "ValueError"
    assert entry["err"]["message"] == "bad thing"
    assert "Traceback" in entry["err"]["stack"]
