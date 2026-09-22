"""The task queue: what the API puts work on and the worker takes it off.

Screening a CV calls an external model and takes seconds to minutes, so it
cannot happen inside the upload request (T11). The request writes the row and
puts a task here; the worker picks it up and the HR watches the status change.

**Redis Streams, not a list.** A list broker pops a job and owns it — if the
worker dies a moment later, that job is gone and nobody knows. A stream
delivers through a consumer group, and a message stays pending until it is
acknowledged, so a worker that dies mid-job leaves the message for another one
to claim. That is the whole reason the queue is here rather than in a thread.

Redis holds tasks, not records: the application's own state is the
`applications` row in PostgreSQL, and a task is only the nudge that says to
look at it. If Redis is lost, no decision is lost with it — the rows are still
there to be re-queued.
"""

from taskiq import AsyncBroker
from taskiq_redis import RedisStreamBroker

# Named for this product rather than left as taskiq's default, because the
# queue shares a Redis database with the rate-limit counters (T06.3) and
# whoever is looking at those keys should be able to tell what they are.
STREAM_NAME = "hr-mitra:tasks"

# Every worker reads under one consumer group, which is what makes a message go
# to exactly one of them and stay pending until it is acknowledged.
CONSUMER_GROUP = "hr-mitra-workers"


def create_broker(redis_url: str) -> AsyncBroker:
    """Build the broker. Connects on first use, like the database engine.

    The same call serves both processes: the API builds one to publish with and
    the worker builds one to consume with. taskiq decides which it is at
    startup, so there is no second configuration to keep in step.
    """
    return RedisStreamBroker(
        url=redis_url,
        queue_name=STREAM_NAME,
        consumer_group_name=CONSUMER_GROUP,
    )
