"""The worker process: `taskiq worker app.worker:build_broker` (see compose).

The same image as the API with a different command, so there is one thing to
build, one set of dependencies and one place a bug can be. What differs is
what the process does with its time: the API answers requests, the worker
takes tasks off the queue in `app/core/queue.py`.

A task is registered here rather than declared in its feature, so that a
feature never has to import the broker to define its work, and so that what a
task needs to run (a session factory, the object store, the model client) is
built by the process that runs it rather than by whichever process imported the
module.

Two tasks now: reading a job's requirements out of its description (T13.1), and
taking one uploaded CV all the way to a decision (T17.3), text, then
candidate, then screening. **The second is the one
`POST /jobs/{id}/applications` has been enqueuing since T14.1**, and registering
it here is what finally makes an uploaded CV move.
"""

import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from taskiq import AsyncBroker

from app.core.config import ConfigurationError, load_settings
from app.core.db import create_database_engine, create_session_factory
from app.core.error_reporting import init_error_reporting
from app.core.llm import create_llm_client
from app.core.logs import configure_logging
from app.core.mailer import create_mailer
from app.core.metrics import serve_worker_metrics, start_task_series
from app.core.ownership import Scope
from app.core.queue import (
    MetricsMiddleware,
    TimeLimitMiddleware,
    TraceMiddleware,
    create_broker,
    create_schedule_source,
    retry_middleware,
)
from app.core.redis import create_redis_client
from app.core.storage import create_object_store
from app.core.voice import create_voice_client
from app.features.applications.screening import REQUEUE_TASK, SCREENING_TASK
from app.features.applications.tasks import (
    FailApplicationMiddleware,
    requeue_stranded_task,
    screen_application_task,
)
from app.features.interviews import service as interviews
from app.features.interviews import tasks as interview_tasks
from app.features.interviews.names import GIVE_BACK_TASK, INVITE_TASK, SCORE_TASK, UNSENT_TASK
from app.features.jobs.requirements import EXTRACTION_TASK
from app.features.jobs.tasks import extract_requirements_task
from app.features.retention.tasks import PURGE_TASK, purge_task
from app.features.task_runs.middleware import TaskRunMiddleware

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
    error, the same bargain `create_app` makes for the API.
    """
    try:
        settings = load_settings()
        # Built here, not on the first CV: an API key that is missing or a
        # model that was never named should stop this process at startup, where
        # somebody is watching a deploy, not hours later, inside a task.
        llm = create_llm_client(settings)
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from None

    configure_logging(settings.log_level, service=SERVICE_NAME)
    # Every process reports its own errors: a crash in the worker is invisible
    # from the API's, and the worker is where the screening happens (T28.2).
    init_error_reporting(settings)
    # Before the broker, so a task that runs immediately is already counted
    # somewhere something can read.
    serve_worker_metrics(settings.worker_metrics_port)
    redis_url = str(settings.redis_url)
    broker = create_broker(redis_url)

    # The worker's own pool, separate from the API's: two processes, two sets
    # of connections, and PostgreSQL counts them together, which is why both
    # are small. Building it opens nothing; the first task to run does.
    engine = create_database_engine(str(settings.database_url))
    session_factory = create_session_factory(engine)

    # The worker downloads the CV it is about to read (T15.2), so it needs the
    # bucket as much as the API does. Built here for the same reason as the
    # engine: it connects on first use, not now.
    store = create_object_store(settings)

    # The interview (D21): emails from the worker too, and the voice client
    # for transcribing a completed call. Built before the middlewares, since
    # the one that gives up on a score emails the HR.
    mailer = create_mailer(settings)

    # Order matters only in that both must see the same message: retries are
    # scheduled by the first, and the second records the failure once there are
    # none left. Each reads the attempt count off the message rather than from
    # the other, so neither depends on being registered first.
    broker.add_middlewares(
        # First, so the two below log under the trace of the request that
        # queued the work rather than under none.
        TraceMiddleware(),
        # Before any task runs, so none can outlive the reclaim window and be
        # handed to a second worker while the first is still on it.
        TimeLimitMiddleware(),
        # The history the owner reads (T42.1): every attempt, and how it ended.
        # It never raises, so where it sits cannot stop a task.
        TaskRunMiddleware(lambda: session_factory),
        # Counts every task that finishes, either way (T28.1). Before the two
        # below, so a task they act on is counted exactly once whatever they do.
        MetricsMiddleware(),
        # The source is where a delayed retry is filed; `app/scheduler.py` is
        # the process that reads it back and puts the task on the queue when
        # the wait is up. **A worker running without that process retries
        # nothing**, the schedules pile up in Redis unread.
        retry_middleware(create_schedule_source(redis_url)),
        FailApplicationMiddleware(session_factory),
        # The same for a call the model could not score: the HR decides.
        interview_tasks.UnscoredInterviewMiddleware(session_factory, mailer, settings),
    )

    broker.register_task(extract_requirements_task(session_factory, llm), task_name=EXTRACTION_TASK)
    # **The task every upload has been queuing since T14.1.** Until this line
    # existed the worker logged "task not found" once per CV and every
    # application sat at UPLOADED.
    voice = create_voice_client(settings)

    async def invite_if_passed(session: AsyncSession, scope: Scope, application_id: UUID) -> None:
        await interviews.invite_if_due(session, scope, mailer, llm, settings, application_id)

    broker.register_task(
        screen_application_task(session_factory, store, llm, invite_if_passed),
        task_name=SCREENING_TASK,
    )
    broker.register_task(
        interview_tasks.invite_task(session_factory, mailer, llm, settings), task_name=INVITE_TASK
    )
    broker.register_task(
        interview_tasks.score_task(session_factory, store, voice, llm, mailer, settings),
        task_name=SCORE_TASK,
    )
    # **The first task nothing enqueues.** The other two are put on the queue by
    # a request; this one is put there by `app/scheduler.py` on a timer, which
    # is why it takes no arguments, there is no caller and no row it is about.
    broker.register_task(
        purge_task(session_factory, store, settings.retention_days), task_name=PURGE_TASK
    )
    # The second, every few minutes: a CV whose screening was never queued.
    # Reads the queue's depth, so it has a Redis client of its own.
    broker.register_task(
        requeue_stranded_task(session_factory, broker, create_redis_client(redis_url)),
        task_name=REQUEUE_TASK,
    )
    # The third: a whole interview call whose recording never arrived.
    broker.register_task(
        interview_tasks.complete_unsent_task(session_factory, broker, settings),
        task_name=UNSENT_TASK,
    )
    # Hourly: an AI phone screen back for every link that ran out unused.
    broker.register_task(
        interview_tasks.give_back_expired_task(session_factory), task_name=GIVE_BACK_TASK
    )
    # At zero before any task runs, so the first one after a restart counts.
    start_task_series(
        (
            EXTRACTION_TASK,
            SCREENING_TASK,
            PURGE_TASK,
            INVITE_TASK,
            SCORE_TASK,
            REQUEUE_TASK,
            UNSENT_TASK,
            GIVE_BACK_TASK,
        )
    )

    # The same line the API writes, for the same reason: it is the fastest way
    # to catch a deploy that took the wrong configuration.
    logger.info(
        "worker started",
        extra={"event": "worker.started", "environment": settings.app_env},
    )
    return broker
