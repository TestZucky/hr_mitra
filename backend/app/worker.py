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
from app.core.logs import configure_logging
from app.core.queue import create_broker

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
    broker = create_broker(str(settings.redis_url))

    # The same line the API writes, for the same reason: it is the fastest way
    # to catch a deploy that took the wrong configuration.
    logger.info(
        "worker started",
        extra={"event": "worker.started", "environment": settings.app_env},
    )
    return broker
