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


def test_a_token_count_is_a_number_not_a_token() -> None:
    """The redaction rule matches `token` anywhere in a field name, which is
    right for `apiToken` above and wrong for the two counts a model call logs
    (T12.3). The exception is by exact name, so a `refreshToken` beside them is
    still caught."""
    record = logging.LogRecord("tests", logging.INFO, __file__, 1, "model call", None, None)
    record.input_tokens = 1000
    record.output_tokens = 500
    record.refreshToken = "sk-live-123"

    entry = json.loads(JsonFormatter().format(record))

    assert entry["input_tokens"] == 1000
    assert entry["output_tokens"] == 500
    assert entry["refreshToken"] == "[REDACTED]"
