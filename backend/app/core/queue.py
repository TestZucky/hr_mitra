"""The task queue: what the API puts work on and the worker takes it off.

Screening a CV calls an external model and takes seconds to minutes, so it
cannot happen inside the upload request (T11). The request writes the row and
puts a task here; the worker picks it up and the HR watches the status change.

**Redis Streams, not a list.** A list broker pops a job and owns it, if the
worker dies a moment later, that job is gone and nobody knows. A stream
delivers through a consumer group, and a message stays pending until it is
acknowledged, so a worker that dies mid-job leaves the message for another one
to claim. That is the whole reason the queue is here rather than in a thread.

Redis holds tasks, not records: the application's own state is the
`applications` row in PostgreSQL, and a task is only the nudge that says to
look at it. If Redis is lost, no decision is lost with it, the rows are still
there to be re-queued.
"""

import logging
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Annotated, Any
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError, ResponseError
from sqlalchemy.ext.asyncio import AsyncSession
from taskiq import (
    AckableMessage,
    AsyncBroker,
    ScheduleSource,
    TaskiqMessage,
    TaskiqMiddleware,
    TaskiqResult,
)
from taskiq.kicker import AsyncKicker
from taskiq.middlewares import SmartRetryMiddleware
from taskiq_redis import ListRedisScheduleSource, RedisStreamBroker

from app.core.db import after_commit, db_session
from app.core.errors import ServiceUnavailableError
from app.core.logs import trace_id_var
from app.core.metrics import record_task

logger = logging.getLogger(__name__)

# Named for this product rather than left as taskiq's default, because the
# queue shares a Redis database with the rate-limit counters (T06.3) and
# whoever is looking at those keys should be able to tell what they are.
STREAM_NAME = "hr-mitra:tasks"

# Every worker reads under one consumer group, which is what makes a message go
# to exactly one of them and stay pending until it is acknowledged.
CONSUMER_GROUP = "hr-mitra-workers"

# Four attempts in total, not four retries on top of the first. Bounded
# because the failures worth retrying are the transient ones, a model that
# timed out, a database that was briefly away, and a CV that fails for a
# reason that will not change should reach the HR as FAILED within minutes
# rather than after an hour of hope.
MAX_ATTEMPTS = 4

# The wait before the first retry; each one after waits this much longer
# (30s, 60s, 90s). **Sized to outlast a model outage, not a blip**: the SDK
# already rides out a blip inside one call (`app/core/llm.py`), so what reaches
# the queue is a provider that has been down for a while. Three minutes of
# waiting in all, where the five seconds this used to be spent every attempt
# inside the same twenty seconds of the outage.
RETRY_DELAY_SECONDS = 30

# The ceiling on that wait once it starts growing.
MAX_RETRY_DELAY_SECONDS = 300

# How long a message may sit unacknowledged before another worker claims it.
# **This is the recovery window**: a worker killed mid-task never acknowledges
# its message, and this is how long the CV waits before somebody picks it up.
#
# It cannot be short. A message is reclaimed on *idleness*, which a worker that
# is simply slow looks exactly like, so a value below the longest honest
# screening would let a second worker start on a CV the first is still working
# through, and the HR would pay for two model calls. Screening takes seconds to
# minutes (T11), so ten minutes leaves room and still bounds how long a crash
# costs. taskiq's default, kept deliberately rather than by accident.
RECLAIM_AFTER_MS = 600_000

# The longest any task may run before it is stopped and counted as a failed
# attempt. **Below the reclaim window, and that is its whole job**: a message is
# reclaimed on idleness, and a task still running at ten minutes looks exactly
# like a dead one, so without a limit a slow screening would be handed to a
# second worker while the first was still paying for its model call. Eight
# minutes is past the worst honest screening (three model attempts of a minute
# each, twice) and the transcription and scoring of a ten-minute call.
TASK_TIME_LIMIT_SECONDS = 480

# How many messages the worker takes off the stream at once. **One**, because
# the reclaim clock starts when a message is read, not when its task starts.
# taskiq asks the broker for the next message only once one of the four slots
# (`--max-async-tasks`) is free, so reading one means it starts at once and its
# idle time is its own run, which `TASK_TIME_LIMIT_SECONDS` keeps inside the
# window. taskiq-redis reads 100 by default: ninety-six waiting their turn with
# the clock running, to be handed out again at ten minutes while this worker
# was still coming to them, and screened twice. A round trip per message is
# nothing against a model call per message.
READ_AT_ONCE = 1

# Where a retry waiting for its turn is kept. Named for this product for the
# same reason as the stream: these keys share a Redis database with the queue
# and the rate-limit counters.
SCHEDULE_PREFIX = "hr-mitra:schedule"

# Set on every task, and read back on the worker so its log lines join up with
# the request that queued the work.
TRACE_ID_LABEL = "trace_id"


class TryLater(Exception):
    """Raised by a task that is not ready to run yet, so the queue runs it
    again after the retry delay. Expected, not a failure: it is still logged,
    but `error_reporting` does not report it."""


def trace_labels() -> dict[str, str]:
    """The trace of whatever is enqueueing, to send with the task.

    Called inside the request, where `RequestLoggingMiddleware` has already put
    the trace on the context, which is the only place it can be read from.
    """
    return {TRACE_ID_LABEL: trace_id_var.get() or uuid4().hex}


class TraceMiddleware(TaskiqMiddleware):
    """Puts the enqueuing request's trace ID on every line the task logs.

    Without it the work an upload caused is unfindable: the request has a trace
    and the screening that follows has none, so the two halves of one story sit
    in different places with nothing joining them.
    """

    async def pre_execute(self, message: TaskiqMessage) -> TaskiqMessage:
        """Bind the trace for the rest of this task.

        Nothing resets it, on purpose: each message runs in its own asyncio
        task, which took a copy of the context when it was created, so the
        value dies with the task and cannot leak into the next one or into
        another running beside it.

        A task that arrives without a trace gets a new one rather than none.
        Its lines then join up with each other, which is most of the value.
        """
        raw = message.labels.get(TRACE_ID_LABEL)
        trace_id_var.set(str(raw) if raw else uuid4().hex)
        return message


class TimeLimitMiddleware(TaskiqMiddleware):
    """Gives every task `TASK_TIME_LIMIT_SECONDS` unless it was sent with a
    limit of its own.

    taskiq enforces a `timeout` label but sets none, and a task is published by
    name from several places (an upload, the stranded sweep, a retry), so the
    label is added here, where every task passes, rather than at each of them.
    A task stopped by it fails like any other, and is retried like any other.
    """

    async def pre_execute(self, message: TaskiqMessage) -> TaskiqMessage:
        message.labels.setdefault("timeout", TASK_TIME_LIMIT_SECONDS)
        return message


class MetricsMiddleware(TaskiqMiddleware):
    """Counts every task that finishes, and how long it took (T28.1).

    **Both outcomes.** A success-only counter makes a task that always fails
    invisible, and that is the one worth waking somebody for. `post_execute`
    is called either way and carries the result, so one hook answers both
    rather than two that can disagree about how many ran.

    The duration comes from taskiq's own `execution_time` rather than a clock
    started in `pre_execute`: this middleware may not be the outermost one, and
    a number that silently included another middleware's work would be measuring
    the wrong thing.

    The label is the **task name**, a fixed set decided in `app/worker.py`,
    never an argument, which is an application id.
    """

    async def post_execute(self, message: TaskiqMessage, result: TaskiqResult[object]) -> None:
        record_task(
            message.task_name,
            "failed" if result.is_err else "succeeded",
            result.execution_time,
        )


def create_schedule_source(redis_url: str) -> ListRedisScheduleSource:
    """Where a retry waits out its delay, and what the scheduler reads back.

    **This is the piece that makes the delay real** (T11.2b). Without it
    `SmartRetryMiddleware` computes a delay and then re-sends immediately with
    the number as a label the stream broker does not read, measured, three
    attempts inside ten milliseconds.

    `ListRedisScheduleSource` files a timed schedule under the *minute* it is
    due, so the scheduler finds it by reading one key rather than scanning
    everything. The cost is that a schedule due in the next minute is invisible
    to a poll taken in this one, which is why the scheduler polls for new
    schedules every few seconds rather than at taskiq's default of once a
    minute, see the `scheduler` service in compose.yaml.

    `skip_past_schedules` is left at its default of False, which is what makes
    the source sweep minute buckets already gone by on every poll. It costs a
    `SCAN` per poll, and it buys the only recovery there is: a bucket missed
    because the scheduler was restarting is picked up on the next poll instead
    of leaving a CV in PROCESSING with nothing left to move it.
    """
    return ListRedisScheduleSource(url=redis_url, prefix=SCHEDULE_PREFIX)


def retry_middleware(schedule_source: ScheduleSource) -> SmartRetryMiddleware:
    """Bounded, spread-out retries for every task.

    `default_retry_label=True` is the important one: taskiq retries **nothing**
    by default and waits to be told task by task, so a task whose label somebody
    forgot would fail once and vanish. Here that is a CV nobody screened and
    nobody was told about, so the default is inverted, a task that should not
    be retried says so, rather than the other way round.

    **The source is not optional.** Passing it is the difference between a
    retry that waits and one that does not, and taskiq's signature makes it
    default to None, so it is required here, where forgetting it would put
    the failure back exactly as it was found, silently.

    The jitter matters: a batch of CVs is uploaded at once and fails at once,
    and without it every one of them would come back at the same instant and
    knock over whatever had just recovered.
    """
    return SmartRetryMiddleware(
        default_retry_count=MAX_ATTEMPTS,
        default_retry_label=True,
        default_delay=RETRY_DELAY_SECONDS,
        use_jitter=True,
        # taskiq's name for it; the growth is `delay * attempt`, so 30s then
        # 60s rather than a doubling. Capped below either way.
        use_delay_exponent=True,
        max_delay_exponent=MAX_RETRY_DELAY_SECONDS,
        schedule_source=schedule_source,
    )


def out_of_attempts(message: TaskiqMessage) -> bool:
    """Whether the attempt that just failed was this task's last.

    For a middleware that turns the last failure into something a person can
    see. The arithmetic is `SmartRetryMiddleware`'s exactly, the attempt that
    just failed counted against the same label, because the two must agree on
    which failure was the last one.
    """
    attempts = int(message.labels.get("_retries", 0)) + 1
    return attempts >= int(message.labels.get("max_retries", MAX_ATTEMPTS))


class ReclaimingStreamBroker(RedisStreamBroker):
    """`RedisStreamBroker`, but a crashed worker's message is actually recovered.

    The library reclaims abandoned messages only *after* a batch of new ones
    arrives: its loop does `xreadgroup`, and on an empty read it `continue`s
    straight past the `XAUTOCLAIM` that would pick up work whose worker died.
    On a quiet queue, which is exactly what a queue looks like after the last
    CV of a batch crashed its worker, nothing is ever reclaimed, and that CV
    stays in PROCESSING until somebody happens to upload again. Measured
    against a real Redis before this was written, and
    `tests/test_crash_recovery.py` fails without it.

    So the loop is reimplemented here with one difference: the reclaim runs on
    every pass, whether or not new work arrived. That is the whole change.

    **This overrides a library internal, so it can drift.** The crash test is
    what makes that loud rather than silent: if a future taskiq-redis changes
    this loop, the test fails rather than the recovery quietly stopping.
    """

    async def listen(self) -> AsyncGenerator[AckableMessage]:
        async with Redis(connection_pool=self.connection_pool) as redis_conn:
            while True:
                fetched = await redis_conn.xreadgroup(
                    self.consumer_group_name,
                    self.consumer_name,
                    {self.queue_name: ">"},
                    block=self.block,
                    noack=False,
                    count=self.count,
                )
                # redis-py's stubs say a reply might be a string, which is why
                # taskiq-redis carries the same ignores on the same two lines.
                for _, messages in fetched or []:  # type: ignore[str-unpack]
                    for message_id, message in messages:  # type: ignore[str-unpack,union-attr]
                        yield self._ackable(message_id, message)

                # The library's `continue` on an empty read lives here, and is
                # the bug: on an idle queue this is the only thing that brings
                # a dead worker's message back.
                #
                # Indexed rather than unpacked: XAUTOCLAIM answers with two
                # elements on Redis 6 and three on Redis 7, so `a, b = ...`
                # raises against the version this actually runs on, and it
                # raises *inside the listen loop*, where it stops the worker
                # consuming anything at all.
                claimed = await redis_conn.xautoclaim(
                    name=self.queue_name,
                    groupname=self.consumer_group_name,
                    consumername=self.consumer_name,
                    min_idle_time=self.idle_timeout,
                    count=self.unacknowledged_batch_size,
                )
                for message_id, message in claimed[1]:
                    yield self._ackable(message_id, message)

    def _ackable(self, message_id: Any, message: Any) -> AckableMessage:
        """One message, with the callback that acknowledges it.

        `Any` because redis-py types a reply as text while this pool decodes
        nothing, the payload really is bytes under a `bytes` key, which is
        how the library writes and reads it.
        """
        return AckableMessage(
            data=message[b"data"],
            ack=self._ack_generator(id=message_id, queue_name=self.queue_name),
        )


def create_broker(redis_url: str, *, reclaim_after_ms: int = RECLAIM_AFTER_MS) -> AsyncBroker:
    """Build the broker. Connects on first use, like the database engine.

    The same call serves both processes: the API builds one to publish with and
    the worker builds one to consume with. taskiq decides which it is at
    startup, so there is no second configuration to keep in step.
    """
    return ReclaimingStreamBroker(
        url=redis_url,
        queue_name=STREAM_NAME,
        consumer_group_name=CONSUMER_GROUP,
        # Named rather than left to the library's default, because it is the
        # recovery window and a test needs to be able to shorten it, waiting
        # ten minutes to prove a crash is survived is not a test anybody runs.
        idle_timeout=reclaim_after_ms,
        xread_count=READ_AT_ONCE,
    )


class TaskQueue:
    """The publishing half of the queue: what a request puts work on.

    **Published after the request's transaction commits, not during it.** A
    request's session commits in `db_session`'s finalizer, *after* the handler
    has returned, so a task sent from inside the handler can be picked up by a
    worker before the row it is about exists, a race measured in the
    milliseconds it takes Redis to hand the message over, which is less than
    the commit takes. The publish is handed to `db.after_commit`, which runs it
    once the commit has landed, and never for a request that failed, so no
    work is queued about a row that was rolled back.

    (It used to go to the response's background tasks, on the belief that
    those ran after the commit. They run before it: FastAPI runs them ahead of
    a dependency's code after `yield`. That is the race that left CVs at
    UPLOADED for good.)

    So `enqueue` does not block and cannot be awaited: it records what to send.
    One of these is built per request, because what it defers to belongs to
    that request.
    """

    def __init__(self, broker: AsyncBroker, after_commit: BackgroundTasks) -> None:
        self._broker = broker
        self._after_commit = after_commit

    def enqueue(
        self, task_name: str, *, labels: dict[str, str] | None = None, **arguments: Any
    ) -> None:
        """Send `task_name` once this request's transaction has committed.

        The trace is read here rather than in the publish, because by then the
        request's context is gone and every task would carry a fresh id
        belonging to nothing.

        `labels` are what middleware on the worker reads off the message without
        running the task, `FailApplicationMiddleware` needs the application and
        its owner to mark a CV failed once the retries are gone, and it has only
        the message to learn them from. The trace is merged in last, so a caller
        cannot overwrite it with one of its own.
        """
        self._after_commit.add_task(
            self._publish, task_name, {**(labels or {}), **trace_labels()}, arguments
        )

    async def _publish(
        self, task_name: str, labels: dict[str, str], arguments: dict[str, Any]
    ) -> None:
        """Put the message on the stream, or say why it could not be.

        **Failing here does not fail anything the caller did**, the row is
        written and committed, and this is the nudge that says to look at it.
        There is no request left to return an error to either: this runs after
        the commit, where an exception would reach the server as an unhandled
        one and tell the HR nothing.

        What it costs is that the work does not happen, so the row is left in
        whatever state says "not done yet" and the line below is the only place
        that says why. Broad, because every client failure, a broken
        connection, a refused one, a timeout, has the same answer here.
        """
        try:
            await AsyncKicker(task_name, self._broker, labels).kiq(**arguments)
        except Exception:
            logger.exception(
                "could not queue a task",
                extra={"event": "task.enqueue_failed", "queueTask": task_name},
            )


async def queue_of(
    request: Request, _session: Annotated[AsyncSession, Depends(db_session)]
) -> TaskQueue:
    """This request's way of putting work on the queue.

    Built per request rather than at startup, because it publishes through
    `after_commit`, which is what puts the send after the session commits.
    **Depends on `db_session`** (the same session the route uses, since
    dependencies are cached per request) so that there is always a commit for
    the send to wait for: a route that queued work without one would otherwise
    queue it into a list nothing ever runs. Started in `features/jobs/routes.py`,
    and came down here when `applications` became the second feature to queue
    work (T14.1).
    """
    return TaskQueue(request.app.state.broker, after_commit(request))


# What a route handler depends on: `queue: Queue`.
Queue = Annotated[TaskQueue, Depends(queue_of)]


@dataclass(frozen=True, slots=True)
class QueueDepth:
    """What is on the queue this moment, read from Redis (T42.2)."""

    # In the stream and not yet handed to any worker. `None` when Redis cannot
    # say, it reports the group's lag as nil after some stream operations.
    waiting: int | None
    # Handed to a worker and not yet acknowledged: running, or held by a
    # worker that died, until another reclaims it.
    held: int
    # Failed attempts filed to run again later (`SmartRetryMiddleware`).
    scheduled_retries: int


async def depth(redis: Redis) -> QueueDepth:
    """Three numbers from Redis, no rows. Zero everywhere before the first task
    ever sent, when neither the stream nor its group exists yet. **503** when
    Redis cannot be reached, a zero then would say the queue is empty."""
    try:
        try:
            groups = await redis.xinfo_groups(STREAM_NAME)
        except ResponseError:  # no such stream yet
            groups = []
        # One data key per filed retry, deleted by the scheduler once it is sent.
        scheduled = 0
        async for _ in redis.scan_iter(match=f"{SCHEDULE_PREFIX}:data:*"):
            scheduled += 1
    except RedisError:
        logger.warning("queue unreadable", extra={"event": "queue.unreadable"})
        raise ServiceUnavailableError("The queue cannot be read right now.") from None
    group = next((g for g in groups if g["name"] == CONSUMER_GROUP), None)
    waiting = 0 if group is None else group.get("lag")
    held = 0 if group is None else int(group["pending"])
    return QueueDepth(
        waiting=None if waiting is None else int(waiting), held=held, scheduled_retries=scheduled
    )
