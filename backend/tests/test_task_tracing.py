"""The trace ID crossing from the request that queued work to the worker that
does it (T11.3).

Without this the two halves of one story sit in different places with nothing
joining them: the upload has a trace and the screening it caused has none, so
"what happened to this CV" cannot be answered from the logs.
"""

import asyncio
import json
import logging

from taskiq import TaskiqMessage

from app.core.logs import JsonFormatter, trace_id_var
from app.core.queue import TRACE_ID_LABEL, TraceMiddleware, trace_labels


def test_the_enqueuing_requests_trace_is_sent_with_the_task() -> None:
    """Read off the context, which is where `RequestLoggingMiddleware` puts it."""
    token = trace_id_var.set("0af7651916cd43dd8448eb211c80319c")
    try:
        assert trace_labels() == {TRACE_ID_LABEL: "0af7651916cd43dd8448eb211c80319c"}
    finally:
        trace_id_var.reset(token)


def test_a_task_queued_outside_a_request_still_gets_a_trace() -> None:
    """The seed, a retry, a future scheduled job: none has a request behind it,
    and lines that join up with each other are most of the value."""
    token = trace_id_var.set(None)
    try:
        labels = trace_labels()
        assert labels[TRACE_ID_LABEL]
        assert labels != trace_labels()
    finally:
        trace_id_var.reset(token)


def test_the_worker_logs_under_the_trace_the_task_carried() -> None:
    """The point of the whole exercise: one identifier spans the upload request
    and the screening it caused."""

    async def check() -> str | None:
        await TraceMiddleware().pre_execute(_message({TRACE_ID_LABEL: "abc123"}))
        return trace_id_var.get()

    assert asyncio.run(check()) == "abc123"


def test_that_trace_reaches_the_json_a_log_line_is_made_of() -> None:
    """Asserting the context variable alone would pass even if the formatter
    stopped reading it, which is the only reason any of this is visible."""

    async def check() -> str:
        await TraceMiddleware().pre_execute(_message({TRACE_ID_LABEL: "abc123"}))
        record = logging.LogRecord("app.worker", logging.INFO, __file__, 1, "screening", None, None)
        return JsonFormatter("hr-worker").format(record)

    entry = json.loads(asyncio.run(check()))
    assert entry["traceId"] == "abc123"
    assert entry["service"] == "hr-worker"


def test_a_task_arriving_without_a_trace_is_given_one() -> None:
    """A task with no trace would write lines that join to nothing at all."""

    async def check() -> str | None:
        await TraceMiddleware().pre_execute(_message({}))
        return trace_id_var.get()

    assert asyncio.run(check())


def _message(labels: dict[str, str]) -> TaskiqMessage:
    return TaskiqMessage(task_id="t", task_name="screen_cv", labels=labels, args=[], kwargs={})
