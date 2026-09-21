import io
import json
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.logs import JsonFormatter
from app.main import create_app

TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"


@pytest.fixture
def client() -> TestClient:
    app = create_app(Settings())

    @app.get("/things/{thing_id}")
    def read_thing(thing_id: str) -> dict[str, str]:
        logging.getLogger("tests.things").info("thing read")
        return {"id": thing_id}

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("boom")

    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def log_output(client: TestClient) -> io.StringIO:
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


def test_one_access_line_per_request_without_url_details(
    client: TestClient, log_output: io.StringIO
) -> None:
    response = client.get("/things/42?email=someone@example.com")

    handler_line, access_line = log_lines(log_output)
    assert access_line["event"] == "http.request"
    assert access_line["method"] == "GET"
    assert access_line["route"] == "/things/{thing_id}"
    assert access_line["status"] == 200
    assert access_line["durationMs"] >= 0
    assert "someone@example.com" not in json.dumps(access_line)
    # The handler's own log line and the response carry the same trace ID.
    assert handler_line["traceId"] == access_line["traceId"] == response.headers["X-Trace-Id"]


@pytest.mark.parametrize(
    ("traceparent", "reused"),
    [
        (f"00-{TRACE_ID}-00f067aa0ba902b7-01", True),
        ('00-"}\n{"forged":"line-00f067aa0ba902b7-01', False),
        (None, False),
    ],
)
def test_trace_id_comes_from_a_valid_traceparent_or_is_generated(
    client: TestClient, traceparent: str | None, reused: bool
) -> None:
    headers = {"traceparent": traceparent} if traceparent else {}

    trace_id = client.get("/things/42", headers=headers).headers["X-Trace-Id"]

    assert (trace_id == TRACE_ID) is reused
    assert len(trace_id) == 32


def test_unhandled_error_is_logged_as_a_500(client: TestClient, log_output: io.StringIO) -> None:
    client.get("/boom")

    access_line = log_lines(log_output)[-1]
    assert access_line["route"] == "/boom"
    assert access_line["status"] == 500
