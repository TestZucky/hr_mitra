"""The scheduler process: `taskiq scheduler app.scheduler:build_scheduler`.

The third process, beside the API and the worker (D12). It owns one job: read
the schedules the worker files in Redis and kick each task onto the queue when
its time comes.

**Why it has to exist at all.** `SmartRetryMiddleware` delays a retry by
filing it as a schedule rather than by sleeping — a worker that slept on a
failed task would hold a slot for the length of the wait, and lose the retry
entirely if the container stopped. Filing it means the wait survives a restart,
and means something has to read the file back. That is this.

Nothing schedules anything periodically yet; T30.1's purge is the first, and it
finds this process already running.

The same image as the API and the worker, with a different command, so there is
one thing to build and one place a bug can be.
"""

import logging

from taskiq import TaskiqScheduler

from app.core.config import ConfigurationError, load_settings
from app.core.error_reporting import init_error_reporting
from app.core.logs import configure_logging
from app.core.queue import create_broker, create_schedule_source

logger = logging.getLogger(__name__)

# Its own name in the logs, like the worker's. The first question asked of a
# retry that never arrived is whether this process was running at the time.
SERVICE_NAME = "hr-scheduler"


def build_scheduler() -> TaskiqScheduler:
    """What the `taskiq` CLI imports and runs.

    A factory rather than a module-level scheduler, for the reason
    `build_broker` is one: settings are read here, where an invalid environment
    stops the process with a readable message instead of an import error.

    No middlewares. This process only publishes — it never executes a task, so
    the retry and failure middlewares have nothing to do here, and the broker
    it kicks through is the worker's own by virtue of being the same stream.
    """
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from None

    configure_logging(settings.log_level, service=SERVICE_NAME)
    # Every process reports its own errors: a crash in the worker is invisible
    # from the API's, and the worker is where the screening happens (T28.2).
    init_error_reporting(settings)

    # The schedule source announces its sweep of past-minute buckets at INFO,
    # and that sweep is every poll — a line every few seconds, forever, saying
    # only that the scheduler is still alive. Raised so this process logs the
    # retries it kicks rather than its own heartbeat; a poll that actually
    # fails is a warning and still comes through.
    logging.getLogger("taskiq.redis_schedule_source").setLevel(logging.WARNING)

    redis_url = str(settings.redis_url)
    scheduler = TaskiqScheduler(
        broker=create_broker(redis_url),
        # The same prefix the worker writes under, which is the whole contract
        # between the two processes.
        sources=[create_schedule_source(redis_url)],
    )

    logger.info(
        "scheduler started",
        extra={"event": "scheduler.started", "environment": settings.app_env},
    )
    return scheduler
