"""A worker and a scheduler the backoff test starts, and a task that always fails.

Its own module because the two have to be importable by *separate processes*:
the wait between retries is produced by a worker filing a schedule and a
scheduler reading it back, so neither half on its own would show anything.

It records attempt times in Redis rather than in memory for the same reason —
three processes have to see the same list.

Not a test itself, and pytest does not collect it: the filename is deliberately
not `test_`.
"""

import os
import time

from redis.asyncio import Redis
from taskiq import AsyncBroker, TaskiqScheduler

from app.core.queue import create_broker, create_schedule_source, retry_middleware
from tests.database import TEST_REDIS_URL

# The subprocesses are given this explicitly; the default is here so that the
# test process can import the module to read the key name below.
REDIS_URL = os.environ.get("RETRY_TEST_REDIS_URL", TEST_REDIS_URL)

# One entry per attempt, each the wall-clock time the task began. The gap
# between two of them is the whole measurement.
ATTEMPTS_KEY = "retry-test:attempts"


async def always_failing_task() -> None:
    """Records when it ran, then fails the way a model timing out would.

    It never succeeds on purpose: a task that recovered would stop retrying,
    and the second attempt is the one being timed.
    """
    client = Redis.from_url(REDIS_URL, decode_responses=True)
    try:
        await client.rpush(ATTEMPTS_KEY, repr(time.time()))
    finally:
        await client.aclose()
    raise RuntimeError("the model timed out")


def build_broker() -> AsyncBroker:
    """What `taskiq worker tests.retry_worker:build_broker` runs.

    The real `retry_middleware`, with the real delay, because the delay is what
    is under test — a shortened one here would leave the production number
    proved by nothing.
    """
    broker = create_broker(REDIS_URL)
    broker.add_middlewares(retry_middleware(create_schedule_source(REDIS_URL)))
    broker.register_task(always_failing_task, task_name="always_failing_task")
    return broker


def build_scheduler() -> TaskiqScheduler:
    """What `taskiq scheduler tests.retry_worker:build_scheduler` runs.

    The same shape as `app/scheduler.py`, minus the settings it loads: this one
    is handed a Redis URL rather than reading the environment, so the test does
    not need a full configuration to start it.
    """
    return TaskiqScheduler(
        broker=create_broker(REDIS_URL),
        sources=[create_schedule_source(REDIS_URL)],
    )
