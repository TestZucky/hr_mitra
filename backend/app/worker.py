"""The worker process: `taskiq worker app.worker:build_broker` (see compose).

The same image as the API with a different command, so there is one thing to
build, one set of dependencies and one place a bug can be. What differs is
what the process does with its time: the API answers requests, the worker
takes tasks off the queue in `app/core/queue.py`.

A task is registered here rather than declared in its feature, so that a
feature never has to import the broker to define its work — and so that what a
task needs to run (a session factory, the model client) is built by the process
that runs it rather than by whichever process imported the module.

Reading a job's requirements is the first of them (T13.1). T14 adds the CV
upload that queues a screening, and T17 writes the screening itself.
"""

import logging

from taskiq import AsyncBroker

from app.core.config import ConfigurationError, load_settings
from app.core.db import create_database_engine, create_session_factory
from app.core.llm import create_llm_client
from app.core.logs import configure_logging
from app.core.queue import (
    TraceMiddleware,
    create_broker,
    create_schedule_source,
    retry_middleware,
)
from app.features.applications.tasks import FailApplicationMiddleware
from app.features.jobs.requirements import EXTRACTION_TASK
from app.features.jobs.tasks import extract_requirements_task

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
        # Built here, not on the first CV: an API key that is missing or a
        # model that was never named should stop this process at startup, where
        # somebody is watching a deploy — not hours later, inside a task.
        llm = create_llm_client(settings)
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from None

    configure_logging(settings.log_level, service=SERVICE_NAME)
    redis_url = str(settings.redis_url)
    broker = create_broker(redis_url)

    # The worker's own pool, separate from the API's: two processes, two sets
    # of connections, and Cloud SQL counts them together — which is why both
    # are small. Building it opens nothing; the first task to run does.
    engine = create_database_engine(str(settings.database_url))
    session_factory = create_session_factory(engine)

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
        FailApplicationMiddleware(session_factory),
    )

    broker.register_task(extract_requirements_task(session_factory, llm), task_name=EXTRACTION_TASK)

    # The same line the API writes, for the same reason: it is the fastest way
    # to catch a deploy that took the wrong configuration.
    logger.info(
        "worker started",
        extra={"event": "worker.started", "environment": settings.app_env},
    )
    return broker
