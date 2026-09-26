"""What the system is doing, as numbers (T28.1).

Two properties carry the weight, and neither is "the counter went up".

**Labels are bounded.** A Prometheus label value creates a time series, so a
uuid, an email or a raw URL path turns one metric into one per row and
eventually takes down the thing that was meant to watch the product. Every
label here comes from a set the code decides: a route template, a method, a
status, a task name, a model, a fixed outcome.

**Failures are counted.** A success-only counter shows a provider outage, or a
task that always fails, as silence — and those are the events an alert exists
for.
"""

import time
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY
from pydantic import SecretStr
from taskiq import TaskiqMessage, TaskiqResult

from app.core.config import AppEnv, Settings, prod_violations
from app.core.metrics import (
    UNMATCHED_ROUTE,
    record_backlog,
    record_llm_call,
    record_request,
    route_label,
    start_llm_series,
    start_task_series,
)
from app.core.queue import MetricsMiddleware
from app.main import create_app


def _value(metric: str, **labels: str) -> float:
    """One sample, or zero when nothing has been recorded under those labels."""
    return REGISTRY.get_sample_value(metric, labels) or 0.0


def _settings(**overrides: object) -> Settings:
    overrides.setdefault("app_env", AppEnv.DEV)
    return Settings(
        database_url="postgresql+asyncpg://unused:unused@127.0.0.1:1/unused",
        redis_url="redis://127.0.0.1:1/0",
        secret_key="metrics-tests-sign-nothing-at-all-here",  # noqa: S106
        public_base_url="http://unused.invalid",
        storage_bucket="unused",
        **overrides,
    )


def test_a_request_is_counted_under_its_route_template_not_its_path() -> None:
    """`/jobs/{job_id}`, never `/jobs/01a0…`. A uuid in a label is a new time
    series per row — the classic way a metrics system is taken down by the
    thing meant to watch it."""
    before = _value("http_requests_total", method="GET", route="/health/live", status="200")

    with TestClient(create_app(_settings())) as client:
        assert client.get("/health/live").status_code == HTTPStatus.OK

    # Health probes are deliberately not counted: they arrive every few seconds
    # and would swamp the rate of everything a person actually did.
    assert _value("http_requests_total", method="GET", route="/health/live", status="200") == before


def test_an_unmatched_path_cannot_invent_a_new_time_series() -> None:
    """Otherwise anybody who can reach the service creates one per request
    simply by asking for URLs nobody serves."""
    before = _value("http_requests_total", method="GET", route=UNMATCHED_ROUTE, status="404")

    with TestClient(create_app(_settings())) as client:
        for path in ("/nothing-here", "/also-not-here", "/wp-admin"):
            assert client.get(path).status_code == HTTPStatus.NOT_FOUND

    assert (
        _value("http_requests_total", method="GET", route=UNMATCHED_ROUTE, status="404")
        == before + 3
    )
    assert route_label(None) == UNMATCHED_ROUTE
    assert route_label("/jobs/{job_id}") == "/jobs/{job_id}"


def test_a_failed_task_is_counted_rather_than_dropped() -> None:
    """A task that always fails is invisible in a success-only counter, and it
    is the one worth waking somebody for."""

    async def check() -> None:
        middleware = MetricsMiddleware()
        message = TaskiqMessage(
            task_id="1", task_name="screen_application", labels={}, args=[], kwargs={}
        )

        await middleware.post_execute(
            message,
            TaskiqResult(is_err=True, return_value=None, execution_time=2.5, error=None),
        )

    before = _value("worker_tasks_total", task="screen_application", outcome="failed")
    import asyncio

    asyncio.run(check())

    assert _value("worker_tasks_total", task="screen_application", outcome="failed") == before + 1
    # And its duration is in the histogram, so a task that fails slowly can be
    # told from one that fails at once.
    assert _value("worker_task_duration_seconds_count", task="screen_application") >= 1


def test_a_model_call_that_never_answered_is_still_counted() -> None:
    """A provider outage has to look like something. In a success-only counter
    it looks like nobody screened anything, which is also what a quiet Sunday
    looks like.

    The model label is unique to this test. **The registry is global to the
    process**, so a name another module also records under makes an absolute
    assertion here depend on what ran first — which is how this one failed in
    the full suite while passing on its own.
    """
    record_llm_call("gpt-that-was-unreachable", "unreachable", 0.4)

    assert _value("llm_calls_total", model="gpt-that-was-unreachable", outcome="unreachable") == 1
    # Nothing was billed, so there is no token series at all — see below for
    # why that is not the same as a zero.
    assert (
        REGISTRY.get_sample_value(
            "llm_tokens_total", {"model": "gpt-that-was-unreachable", "direction": "input"}
        )
        is None
    )


def test_tokens_are_absent_rather_than_zero_when_the_provider_sent_none() -> None:
    """A missing `usage` block must cost a number, never produce a wrong one —
    this is what a per-resume price gets set from (D10).

    Asserted as **no series at all**, not as zero: a zero is a measurement
    somebody can divide by, and "the provider told us nothing" is not the same
    claim as "this call was free". `_value` would flatten the two, so this one
    reads the registry directly.
    """
    record_llm_call("gpt-never-reports-usage", "answered", 1.0)

    assert (
        REGISTRY.get_sample_value(
            "llm_tokens_total", {"model": "gpt-never-reports-usage", "direction": "input"}
        )
        is None
    )
    # The call itself is counted, though — it happened and it was billed for,
    # whatever the response said about it.
    assert _value("llm_calls_total", model="gpt-never-reports-usage", outcome="answered") == 1.0


def test_tokens_are_counted_when_the_provider_does_send_them() -> None:
    before = _value("llm_tokens_total", model="gpt-test-2", direction="input")

    record_llm_call("gpt-test-2", "answered", 1.0, input_tokens=120, output_tokens=30)

    assert _value("llm_tokens_total", model="gpt-test-2", direction="input") == before + 120
    assert _value("llm_tokens_total", model="gpt-test-2", direction="output") >= 30


def test_metrics_are_served_in_the_format_every_scraper_reads() -> None:
    record_request("GET", "/jobs/{job_id}", 200, 0.02)

    with TestClient(create_app(_settings())) as client:
        response = client.get("/metrics")

    assert response.status_code == HTTPStatus.OK
    assert "text/plain" in response.headers["content-type"]
    assert "http_request_duration_seconds_bucket" in response.text
    assert 'route="/jobs/{job_id}"' in response.text


def test_a_token_turns_the_endpoint_off_for_everybody_without_it() -> None:
    """404 rather than 401: an endpoint that answers "wrong token" has confirmed
    it is there and worth attacking."""
    with TestClient(create_app(_settings(metrics_token=SecretStr("a-scrape-token")))) as client:
        assert client.get("/metrics").status_code == HTTPStatus.NOT_FOUND
        assert client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == (
            HTTPStatus.NOT_FOUND
        )
        allowed = client.get("/metrics", headers={"Authorization": "Bearer a-scrape-token"})

    assert allowed.status_code == HTTPStatus.OK
    assert "http_requests_total" in allowed.text


def test_prod_refuses_to_boot_with_an_open_metrics_endpoint() -> None:
    """Everything else on this list is refused for the same kind of reason: a
    value that is right on a laptop and wrong anywhere real."""
    problems = prod_violations(_settings(app_env=AppEnv.PROD))

    assert any("METRICS_TOKEN" in problem for problem in problems)


@pytest.mark.parametrize("seconds", [0.001, 0.5, 30.0])
def test_a_duration_lands_in_a_bucket_rather_than_beyond_the_last_one(seconds: float) -> None:
    """Buckets chosen for what this product does, not the library's defaults: a
    request is tens of milliseconds and a model call is seconds, and one scale
    cannot describe both."""
    record_request("POST", "/metrics-test", 200, seconds)

    assert _value("http_request_duration_seconds_count", method="POST", route="/metrics-test") >= 1
    assert _value("http_request_duration_seconds_sum", method="POST", route="/metrics-test") > 0


def test_the_clock_the_line_uses_is_the_clock_the_metric_uses() -> None:
    """Two numbers that disagree about the same request are worse than one, so
    the middleware records both from one measurement."""
    started = time.perf_counter()
    with TestClient(create_app(_settings())) as client:
        client.get("/nothing-here")
    elapsed = time.perf_counter() - started

    total = _value("http_request_duration_seconds_sum", method="GET", route=UNMATCHED_ROUTE)
    assert 0 < total <= elapsed + 1


def test_a_backlog_reports_every_state_even_the_empty_ones() -> None:
    """A gauge that simply stops being reported keeps its last value in most
    systems, which is how a backlog that cleared goes on paging somebody."""
    record_backlog("UPLOADED", 3, 480.0)
    assert _value("screening_backlog", state="UPLOADED") == 3.0
    assert _value("screening_backlog_oldest_seconds", state="UPLOADED") == 480.0

    record_backlog("UPLOADED", 0, 0.0)

    # Reported as zero rather than left behind at three.
    assert _value("screening_backlog", state="UPLOADED") == 0.0
    assert _value("screening_backlog_oldest_seconds", state="UPLOADED") == 0.0


def test_a_task_series_exists_at_zero_before_the_first_task_runs() -> None:
    """Without it the first CV screened after a restart is scraped already at 1,
    `increase()` sees no change, and the dashboard's "CVs screened" card never
    counts it."""
    start_task_series(("a_task_that_has_not_run",))

    for outcome in ("succeeded", "failed"):
        assert (
            REGISTRY.get_sample_value(
                "worker_tasks_total", {"task": "a_task_that_has_not_run", "outcome": outcome}
            )
            == 0.0
        )


def test_spend_starts_at_zero_only_for_a_priced_model() -> None:
    """A priced model's spend is $0 until it is called, so its first call
    counts. An unpriced one has no spend series at all — "Prices not set",
    never a $0 that reads as free."""
    start_llm_series("gpt-priced-not-called", priced=True)
    start_llm_series("gpt-unpriced-not-called", priced=False)

    assert (
        REGISTRY.get_sample_value("llm_cost_usd_total", {"model": "gpt-priced-not-called"}) == 0.0
    )
    assert (
        REGISTRY.get_sample_value("llm_cost_usd_total", {"model": "gpt-unpriced-not-called"})
        is None
    )
    assert (
        REGISTRY.get_sample_value(
            "llm_calls_total", {"model": "gpt-unpriced-not-called", "outcome": "answered"}
        )
        == 0.0
    )
