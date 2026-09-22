"""The worker process: `taskiq worker app.worker:build_broker` (see compose).

The same image as the API with a different command, so there is one thing to
build, one set of dependencies and one place a bug can be. What differs is
what the process does with its time: the API answers requests, the worker
takes tasks off the queue in `app/core/queue.py`.

**No task is registered yet.** T14 is the first thing to enqueue one and T17
writes the screening it runs; until then this process starts, connects and
waits, which is what makes it something the rest of E2 can be built on rather
than a change that lands with the whole epic at once.

A task is registered here rather than declared in its feature, so that a
feature never has to import the broker to define its work:

    from app.features.cv_screenings.tasks import screen_cv
    broker.register_task(screen_cv, task_name="screen_cv")
"""

import logging

from taskiq import AsyncBroker

from app.core.config import ConfigurationError, load_settings
from app.core.db import create_database_engine, create_session_factory
from app.core.logs import configure_logging
from app.core.queue import (
    TraceMiddleware,
    create_broker,
    create_schedule_source,
    retry_middleware,
)
from app.features.applications.tasks import FailApplicationMiddleware

logger = logging.getLogger(__name__)

# The worker's own name in the logs. Without it every line it writes would
# claim to come from the API, and the first question asked of a stuck job is
# which process was holding it.
SERVICE_NAME = "hr-worker"


def build_broker() -> AsyncBroker:
    """What the `taskiq` CLI imports and runs.

    A factory rather than a module-level broker, so that importing this module
    reads no configuration: settings are loaded here, where an invalid
    environment stops the process with a readable message instead of an import
    error — the same bargain `create_app` makes for the API.
    """
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from None

    configure_logging(settings.log_level, service=SERVICE_NAME)
    redis_url = str(settings.redis_url)
    broker = create_broker(redis_url)

    # The worker's own pool, separate from the API's: two processes, two sets
    # of connections, and Cloud SQL counts them together — which is why both
    # are small. Building it opens nothing; the first task to run does.
    engine = create_database_engine(str(settings.database_url))

    # Order matters only in that both must see the same message: retries are
    # scheduled by the first, and the second records the failure once there are
    # none left. Each reads the attempt count off the message rather than from
    # the other, so neither depends on being registered first.
    broker.add_middlewares(
        # First, so the two below log under the trace of the request that
        # queued the work rather than under none.
        TraceMiddleware(),
        # The source is where a delayed retry is filed; `app/scheduler.py` is
        # the process that reads it back and puts the task on the queue when
        # the wait is up. **A worker running without that process retries
        # nothing** — the schedules pile up in Redis unread.
        retry_middleware(create_schedule_source(redis_url)),
        FailApplicationMiddleware(create_session_factory(engine)),
    )

    # The same line the API writes, for the same reason: it is the fastest way
    # to catch a deploy that took the wrong configuration.
    logger.info(
        "worker started",
        extra={"event": "worker.started", "environment": settings.app_env},
    )
    return broker
