"""What the system is doing, as numbers, rate, errors and duration (T28.1).

Logs explain one request. These answer "is the product working right now?"
across all of them, and they are what an alert can be written against: a log
line cannot be compared to the same line five minutes ago without something
counting.

**Every label is bounded, by construction.** A Prometheus label value creates a
new time series, so a user id, an application id or a raw URL path turns one
metric into one per row and eventually takes the scraper down with it. The
labels here are a route *template*, an HTTP method, a status code, a task name,
a model name and a fixed outcome, sets whose size is decided by the code, not
by traffic. `route_label` is the one that would otherwise be attacker-chosen,
and it is the reason unmatched requests are counted under a single value.

**No personal data, and nothing identifying.** Metrics are read by whoever can
reach the monitoring system, which is a wider audience than the logs.
"""

import logging

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    start_http_server,
)

logger = logging.getLogger(__name__)

# Seconds. The buckets are chosen for what this product actually does rather
# than left at the library's defaults: a request is tens of milliseconds, and a
# model call is seconds, so one scale cannot describe both usefully.
REQUEST_BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
# A CV is downloaded, read, parsed and screened: two model calls and a file.
TASK_BUCKETS = (0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0)
MODEL_BUCKETS = (0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 40.0, 80.0)

# What a request matched no route as. **A fixed value, not the path**: without
# it, anybody who can reach the service could create a new time series per
# request simply by asking for a URL nobody serves.
UNMATCHED_ROUTE = "unmatched"

http_requests = Counter(
    "http_requests_total",
    "Requests completed, by method, route template and status.",
    ("method", "route", "status"),
)

http_request_duration = Histogram(
    "http_request_duration_seconds",
    "How long a request took, from the first middleware to the last byte.",
    ("method", "route"),
    buckets=REQUEST_BUCKETS,
)

worker_tasks = Counter(
    "worker_tasks_total",
    "Queued tasks that finished, by task name and outcome.",
    ("task", "outcome"),
)

worker_task_duration = Histogram(
    "worker_task_duration_seconds",
    "How long a queued task took to run.",
    ("task",),
    buckets=TASK_BUCKETS,
)

llm_calls = Counter(
    "llm_calls_total",
    "Model calls, by model and outcome. The rate that costs money.",
    ("model", "outcome"),
)

llm_call_duration = Histogram(
    "llm_call_duration_seconds",
    "How long a model took to answer.",
    ("model",),
    buckets=MODEL_BUCKETS,
)

llm_tokens = Counter(
    "llm_tokens_total",
    "Tokens billed, by model and direction. What a per-resume price is set from.",
    ("model", "direction"),
)

# What the log line already says each call cost, summed. **Only priced calls**:
# with no price configured nothing is added, so the dashboard shows no spend
# rather than a spend of zero.
llm_cost = Counter(
    "llm_cost_usd_total",
    "What model calls cost, in US dollars, by model. Only calls with a price set.",
    ("model",),
)


task_run_record_failures = Counter(
    "task_run_record_failures_total",
    "Writes to task_runs that failed, by the stage of the task being recorded.",
    ("stage",),
)

emails = Counter(
    "emails_total",
    "Emails the product tried to send, by kind and outcome.",
    ("kind", "outcome"),
)


# **Gauges, not counters, and read from the database rather than from this
# process.** Every instance reports the same number because it is a fact about
# the system and not about the instance, which is what makes an alert on it
# mean something whether one container is running or six.
screening_backlog = Gauge(
    "screening_backlog",
    "CVs the pipeline has not finished with, by where they are stuck.",
    ("state",),
)

screening_backlog_oldest_seconds = Gauge(
    "screening_backlog_oldest_seconds",
    "Seconds the oldest unfinished CV has waited, by state. What an alert is written on.",
    ("state",),
)


def route_label(route_path: str | None) -> str:
    """The route template, or the one value every unmatched request shares.

    `/jobs/{job_id}` and never `/jobs/01a0…`: a uuid in a label is a new time
    series per row, which is the classic way a metrics system is taken down by
    the thing that was meant to watch it.
    """
    return route_path or UNMATCHED_ROUTE


def record_request(method: str, route_path: str | None, status: int, seconds: float) -> None:
    """One completed request. Called from the middleware that already times it,
    so there is one clock and one definition of "done"."""
    route = route_label(route_path)
    http_requests.labels(method=method, route=route, status=str(status)).inc()
    http_request_duration.labels(method=method, route=route).observe(seconds)


# How a queued task and a model call can end: the label values `record_task`
# and `record_llm_call` are given, and the series `start_*_series` create.
TASK_OUTCOMES = ("succeeded", "failed")
LLM_OUTCOMES = ("answered", "refused", "unreachable")


def start_task_series(tasks: tuple[str, ...]) -> None:
    """Every task's series, at zero, before any task has run.

    **A counter series only exists from its first increment**, so Prometheus
    first sees it already at 1 and `increase()` counts nothing for it: the first
    CV screened after every restart went missing from the dashboard's cards.
    Created here, the series is scraped at 0 first and every task counts.
    """
    for task in tasks:
        for outcome in TASK_OUTCOMES:
            worker_tasks.labels(task=task, outcome=outcome)
        worker_task_duration.labels(task=task)


def start_llm_series(model: str, *, priced: bool) -> None:
    """This model's call, token and cost series, at zero, for the reason
    `start_task_series` gives. Cost only when priced: a spend of $0 for a model
    nobody priced would read as free rather than as unknown."""
    for outcome in LLM_OUTCOMES:
        llm_calls.labels(model=model, outcome=outcome)
    llm_call_duration.labels(model=model)
    for direction in ("input", "output"):
        llm_tokens.labels(model=model, direction=direction)
    if priced:
        llm_cost.labels(model=model)


def record_task(task: str, outcome: str, seconds: float) -> None:
    """One queued task that finished, either way. **Failures are counted, not
    dropped**, a task that always fails is invisible in a success-only
    counter, and it is the one worth waking somebody for."""
    worker_tasks.labels(task=task, outcome=outcome).inc()
    worker_task_duration.labels(task=task).observe(seconds)


def record_llm_call(
    model: str,
    outcome: str,
    seconds: float,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    cost_usd: float | None = None,
) -> None:
    """One model call. Tokens and cost are counted only when there are any: a
    missing `usage` block or price must cost a number, never a wrong one."""
    llm_calls.labels(model=model, outcome=outcome).inc()
    llm_call_duration.labels(model=model).observe(seconds)
    if input_tokens:
        llm_tokens.labels(model=model, direction="input").inc(input_tokens)
    if output_tokens:
        llm_tokens.labels(model=model, direction="output").inc(output_tokens)
    if cost_usd:
        llm_cost.labels(model=model).inc(cost_usd)


def record_task_run_failure(stage: str) -> None:
    """A write to `task_runs` that did not land (T42). The task ran on, that is
    the rule, so this counter is the only sign the history has a hole."""
    task_run_record_failures.labels(stage=stage).inc()


def record_email(kind: str, outcome: str) -> None:
    """One email, sent or not. `kind` is which one it was, the verification
    code, an owner's sign-in code (T41a), a candidate's interview link, the
    HR's interview result, or feedback to the owner's inbox, a fixed set, so it
    cannot become one series per message.

    No address, and nothing else about who it was to: metrics are read by
    whoever can reach the monitoring system, which is a wider audience than
    the logs. The outcome is the whole point, if every send is failing, nobody
    can finish signing up, and that is invisible in a success-only counter.
    """
    emails.labels(kind=kind, outcome=outcome).inc()


def record_backlog(state: str, waiting: int, oldest_seconds: float) -> None:
    """How many CVs are stuck in one state, and how long the oldest has been.

    **The count alone cannot raise an alert worth waking up for.** A hundred
    CVs in the queue is a busy afternoon; one CV that has been there for an
    hour is a worker that is not running. The age is what tells them apart.
    """
    screening_backlog.labels(state=state).set(waiting)
    screening_backlog_oldest_seconds.labels(state=state).set(oldest_seconds)


def exposition() -> tuple[bytes, str]:
    """Everything collected so far, in the text format every scraper reads."""
    return generate_latest(), CONTENT_TYPE_LATEST


def serve_worker_metrics(port: int) -> None:
    """Open a metrics port on a process that serves no HTTP of its own.

    **Without this, everything the worker counts is counted into a void.** The
    API exposes `/metrics` because it already has a server; the worker is a
    `taskiq` process with no listener, and it is where the screening happens,
    most of the model calls, and every queued task. A counter nothing can read
    is a comment.

    **No token here, unlike the API's.** The worker publishes no port at all
    (see `compose.yaml`, and the deploy it is heading for), so this listens on
    an address only the private network can reach. The moment that stops being
    true, this needs the same check `/metrics` has, which is why it says so
    here rather than in a runbook nobody opens.

    Failing to open the port does not stop the worker. A process that refuses
    to screen CVs because nothing can watch it has the priority backwards.
    """
    try:
        start_http_server(port)
    except OSError as exc:
        logger.warning(
            "could not open the metrics port; the worker runs unwatched",
            extra={"event": "metrics.port_unavailable", "port": port, "err": str(exc)},
        )
        return
    logger.info("serving metrics", extra={"event": "metrics.serving", "port": port})
