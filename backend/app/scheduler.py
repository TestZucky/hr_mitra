"""The scheduler process: `taskiq scheduler app.scheduler:build_scheduler`.

The third process, beside the API and the worker (D12). It owns one job: read
the schedules the worker files in Redis and kick each task onto the queue when
its time comes.

**Why it has to exist at all.** `SmartRetryMiddleware` delays a retry by
filing it as a schedule rather than by sleeping, a worker that slept on a
failed task would hold a slot for the length of the wait, and lose the retry
entirely if the container stopped. Filing it means the wait survives a restart,
and means something has to read the file back. That is this.

**Four periodic jobs**, declared below: T30.1's purge, the sweep that sends
a CV whose screening was never queued, the one that completes an interview
call whose recording never arrived, and the one that gives back the AI phone
screen of an interview link that ran out unused. The purge found this process
already running, which is what D12 bought.

The same image as the API and the worker, with a different command, so there is
one thing to build and one place a bug can be.
"""

import logging

from taskiq import ScheduleSource, TaskiqScheduler
from taskiq.scheduler.scheduled_task import ScheduledTask

from app.core.config import ConfigurationError, load_settings
from app.core.error_reporting import init_error_reporting
from app.core.logs import configure_logging
from app.core.queue import create_broker, create_schedule_source
from app.features.applications.screening import REQUEUE_TASK
from app.features.interviews.names import GIVE_BACK_TASK, UNSENT_TASK
from app.features.retention.tasks import PURGE_TASK

logger = logging.getLogger(__name__)

# Its own name in the logs, like the worker's. The first question asked of a
# retry that never arrived is whether this process was running at the time.
SERVICE_NAME = "hr-scheduler"

# Half past three in the morning, UTC. A quiet hour for a job that reads a
# batch of rows and deletes files, and an odd minute so it does not start in
# the same second as every other cron on the machine.
PURGE_CRON = "30 3 * * *"

# Every five minutes, the sweep for a CV whose screening was never queued. It
# only acts on one that has waited ten minutes, so this bounds how long such a
# CV waits past that, and an idle sweep is one Redis read.
REQUEUE_CRON = "*/5 * * * *"

# Every five minutes, offset from the requeue, the sweep that completes an
# interview call whose recording never arrived. It waits five minutes for the
# upload, so a candidate's result is at most ten minutes behind their call.
UNSENT_CRON = "2-59/5 * * * *"

# Hourly, the sweep that gives back the AI phone screen of a link that ran out
# unused. A link lasts days, so an hour late is nothing to the HR.
GIVE_BACK_CRON = "17 * * * *"


class PeriodicJobs(ScheduleSource):
    """The schedules this product keeps, written down rather than stored.

    **Not `LabelScheduleSource`.** That one reads `schedule` labels off a
    broker's registered tasks, which would mean importing the worker's
    `build_broker()` here, and building that opens the worker's metrics port,
    so this process would start claiming to be the worker. Naming the task is
    enough: the broker on the other end looks it up by name.

    Nothing is written to Redis either, so there is no stale schedule to clean
    up after a rename, and no second place where "when does the purge run"
    could be answered differently. `PURGE_TASK` is imported rather than spelled
    so a rename cannot leave this pointing at a task nobody registers.
    """

    async def get_schedules(self) -> list[ScheduledTask]:
        return [
            ScheduledTask(
                task_name=PURGE_TASK,
                labels={},
                args=[],
                kwargs={},
                cron=PURGE_CRON,
            ),
            ScheduledTask(
                task_name=REQUEUE_TASK,
                labels={},
                args=[],
                kwargs={},
                cron=REQUEUE_CRON,
            ),
            ScheduledTask(
                task_name=UNSENT_TASK,
                labels={},
                args=[],
                kwargs={},
                cron=UNSENT_CRON,
            ),
            ScheduledTask(
                task_name=GIVE_BACK_TASK,
                labels={},
                args=[],
                kwargs={},
                cron=GIVE_BACK_CRON,
            ),
        ]


def build_scheduler() -> TaskiqScheduler:
    """What the `taskiq` CLI imports and runs.

    A factory rather than a module-level scheduler, for the reason
    `build_broker` is one: settings are read here, where an invalid environment
    stops the process with a readable message instead of an import error.

    No middlewares. This process only publishes, it never executes a task, so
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
    # and that sweep is every poll, a line every few seconds, forever, saying
    # only that the scheduler is still alive. Raised so this process logs the
    # retries it kicks rather than its own heartbeat; a poll that actually
    # fails is a warning and still comes through.
    logging.getLogger("taskiq.redis_schedule_source").setLevel(logging.WARNING)

    redis_url = str(settings.redis_url)
    scheduler = TaskiqScheduler(
        broker=create_broker(redis_url),
        # Two sources: the Redis one a delayed retry is filed in, the same
        # prefix the worker writes under, which is the whole contract between
        # the two processes, and the fixed list of jobs this product runs on a
        # timer.
        sources=[create_schedule_source(redis_url), PeriodicJobs()],
    )

    logger.info(
        "scheduler started",
        extra={"event": "scheduler.started", "environment": settings.app_env},
    )
    return scheduler
