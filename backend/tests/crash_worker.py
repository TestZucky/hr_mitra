"""A worker the crash test starts, kills and starts again.

Its own module because it has to be importable by a *separate process*: the
only honest way to show that a killed worker loses nothing is to kill a real
one. It counts in Redis rather than in memory for the same reason — three
processes have to see the same numbers.

Not a test itself, and pytest does not collect it: the filename is deliberately
not `test_`.
"""

import asyncio
import os

from redis.asyncio import Redis
from taskiq import AsyncBroker

from app.core.queue import create_broker
from tests.database import TEST_REDIS_URL

# The subprocess is given this explicitly; the default is here so that the
# test process can import the module to read the key names below.
REDIS_URL = os.environ.get("CRASH_TEST_REDIS_URL", TEST_REDIS_URL)

# Short, because the test has to watch a message be reclaimed and ten minutes
# is not a test anybody runs. Production's window is in `app/core/queue.py`.
RECLAIM_AFTER_MS = int(os.environ.get("CRASH_TEST_RECLAIM_MS", "1000"))

# Long enough that the test can reliably kill the first worker while it is
# still inside the task, short enough that the second one finishing does not
# dominate the suite.
WORK_SECONDS = float(os.environ.get("CRASH_TEST_WORK_SECONDS", "5"))

STARTS_KEY = "crash-test:starts"
COMPLETIONS_KEY = "crash-test:completions"


async def slow_task() -> str:
    """Records that it began, works, then records that it finished.

    The gap between the two is where the first worker is killed, which is what
    makes "started twice, finished once" the thing to assert.
    """
    client = Redis.from_url(REDIS_URL, decode_responses=True)
    try:
        await client.incr(STARTS_KEY)
        await asyncio.sleep(WORK_SECONDS)
        await client.incr(COMPLETIONS_KEY)
    finally:
        await client.aclose()
    return "done"


def build_broker() -> AsyncBroker:
    """What `taskiq worker tests.crash_worker:build_broker` runs.

    No retry middleware on purpose: a retry on *error* would muddle the result,
    and nothing here errors. The redelivery under test is the stream's own —
    a message its worker never acknowledged.
    """
    broker = create_broker(REDIS_URL, reclaim_after_ms=RECLAIM_AFTER_MS)
    broker.register_task(slow_task, task_name="slow_task")
    return broker
