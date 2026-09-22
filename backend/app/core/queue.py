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
from taskiq.middlewares import SmartRetryMiddleware
from taskiq_redis import RedisStreamBroker

# Named for this product rather than left as taskiq's default, because the
# queue shares a Redis database with the rate-limit counters (T06.3) and
# whoever is looking at those keys should be able to tell what they are.
STREAM_NAME = "hr-mitra:tasks"

# Every worker reads under one consumer group, which is what makes a message go
# to exactly one of them and stay pending until it is acknowledged.
CONSUMER_GROUP = "hr-mitra-workers"

# Three attempts in total, not three retries on top of the first. Bounded
# because the failures worth retrying are the transient ones — a model that
# timed out, a database that was briefly away — and a CV that fails for a
# reason that will not change should reach the HR as FAILED quickly rather
# than after twenty minutes of hope.
MAX_ATTEMPTS = 3

# The wait before the first retry. Long enough for a blip to pass, short enough
# that an HR watching the screen sees it resolve.
RETRY_DELAY_SECONDS = 5

# The ceiling on that wait once it starts growing.
MAX_RETRY_DELAY_SECONDS = 60


def retry_middleware() -> SmartRetryMiddleware:
    """Bounded, spread-out retries for every task.

    `default_retry_label=True` is the important one: taskiq retries **nothing**
    by default and waits to be told task by task, so a task whose label somebody
    forgot would fail once and vanish. Here that is a CV nobody screened and
    nobody was told about, so the default is inverted — a task that should not
    be retried says so, rather than the other way round.

    **The delay is computed and then discarded — see T11.2b.** taskiq applies it
    by handing the retry to a schedule source, and with none configured it
    re-sends immediately with the delay as a label that `RedisStreamBroker`
    does not read. Measured: three attempts inside ten milliseconds. So what
    works today is the bound, and what does not is the wait; the settings below
    are left in place because T11.2b turns them on by adding the schedule
    source, and removing them would only hide what is missing.

    The jitter matters more than it looks once it does work: a batch of CVs is
    uploaded at once and fails at once, and without it every one of them would
    come back at the same instant and knock over whatever had just recovered.
    """
    return SmartRetryMiddleware(
        default_retry_count=MAX_ATTEMPTS,
        default_retry_label=True,
        default_delay=RETRY_DELAY_SECONDS,
        use_jitter=True,
        # taskiq's name for it; the growth is `delay * attempt`, so 5s then 10s
        # rather than a doubling. Capped below either way.
        use_delay_exponent=True,
        max_delay_exponent=MAX_RETRY_DELAY_SECONDS,
    )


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
