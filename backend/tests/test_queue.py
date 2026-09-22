"""The queue mechanism, against a real Redis: publish, consume, and what is
left behind when a worker does not finish.

No task is registered in `app/worker.py` yet — T14 enqueues the first one and
T17 writes the screening it runs — so these register one of their own. What is
under test is the wiring beneath that: a task published by one broker is run by
another, and the delivery is a consumer group rather than a pop, which is what
T11.2 and T11.3 build their reliability on.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager
from typing import Any

import pytest
from taskiq import AsyncBroker
from taskiq.decor import AsyncTaskiqDecoratedTask
from taskiq.receiver import Receiver

from app.core.logs import JsonFormatter
from app.core.queue import CONSUMER_GROUP, STREAM_NAME, create_broker
from app.core.redis import create_redis_client
from app.worker import SERVICE_NAME
from tests.database import TEST_REDIS_URL, emptied_redis


@pytest.fixture(autouse=True)
def empty_redis() -> None:
    """Skips this module, with a reason, when the stack is not up — and starts
    each test from an empty stream, since a queue is state that outlives a
    test by design."""

    async def flush() -> None:
        client = await emptied_redis()
        await client.aclose()

    asyncio.run(flush())


def test_a_task_published_by_one_broker_is_run_by_another() -> None:
    """The whole point of the process split: the API publishes and a separate
    process does the work. Two brokers on purpose — in production they are two
    containers that share nothing but Redis.

    Both register the task, because both run the same image and therefore the
    same code. Only the worker's copy ever executes."""
    ran: list[str] = []

    async def check() -> None:
        async with _consumer() as worker, _publisher() as api:
            _probe_task(worker, ran)
            # The API's copy of the same function: it publishes and never runs,
            # which is why nothing is appended to this list.
            await _probe_task(api, []).kiq("hello")

            await _receive_one(worker)

        assert ran == ["hello"]

    asyncio.run(check())


def test_publishing_does_not_need_a_worker_to_be_listening() -> None:
    """The upload request returns whether or not a worker is up (T14): the task
    waits on the stream instead of the HR waiting on the screening."""

    async def check() -> None:
        async with _consumer() as worker:
            await _probe_task(worker, []).kiq("hello")

        client = create_redis_client(TEST_REDIS_URL)
        try:
            assert await client.xlen(STREAM_NAME) == 1
        finally:
            await client.aclose()

    asyncio.run(check())


def test_the_queue_is_a_consumer_group_rather_than_a_pop() -> None:
    """Why the broker is `RedisStreamBroker` and not a list: a list pops a job
    and the worker owns it, so a worker that dies takes the job with it. A
    consumer group leaves the message pending until it is acknowledged, which
    is what lets T11.3 kill a worker and still see the job finish."""

    async def check() -> None:
        async with _consumer() as worker:
            await _probe_task(worker, []).kiq("hello")

            client = create_redis_client(TEST_REDIS_URL)
            try:
                groups = await client.xinfo_groups(STREAM_NAME)
                assert [group["name"] for group in groups] == [CONSUMER_GROUP]
            finally:
                await client.aclose()

    asyncio.run(check())


def test_the_worker_logs_under_its_own_service_name() -> None:
    """Two processes now write to one log stream, so every line has to say
    which wrote it: a worker line reading `hr-api` sends whoever is chasing a
    stuck task to the wrong container. `test_logs.py` covers the format; this
    is about the name the worker gives itself."""
    record = logging.LogRecord("app.worker", logging.INFO, __file__, 1, "taking a task", None, None)

    entry = json.loads(JsonFormatter(SERVICE_NAME).format(record))

    assert entry["service"] == "hr-worker"


@asynccontextmanager
async def _publisher() -> AsyncIterator[AsyncBroker]:
    """A broker in the role the API plays: it publishes and never consumes."""
    broker = create_broker(TEST_REDIS_URL)
    await broker.startup()
    try:
        yield broker
    finally:
        await broker.shutdown()


@asynccontextmanager
async def _consumer() -> AsyncIterator[AsyncBroker]:
    """A broker in the role the worker plays. `is_worker_process` is what makes
    startup declare the consumer group, so it has to be set before it runs."""
    broker = create_broker(TEST_REDIS_URL)
    broker.is_worker_process = True
    await broker.startup()
    try:
        yield broker
    finally:
        await broker.shutdown()


# `register_task` carries the wrapped function's return type through, and for
# an async one that is the coroutine rather than the `str` it resolves to.
def _probe_task(
    broker: AsyncBroker, ran: list[str]
) -> AsyncTaskiqDecoratedTask[Any, Coroutine[Any, Any, str]]:
    """Register a task on a broker and hand back the handle used to publish it.

    `ran` records the call, so a test can tell which broker actually executed.
    """

    async def probe(value: str) -> str:
        ran.append(value)
        return value

    return broker.register_task(probe, task_name="probe")


async def _receive_one(broker: AsyncBroker) -> None:
    """Run exactly one message, the way the worker process does — through
    taskiq's own receiver, so the test exercises the real execution path
    rather than calling the function itself."""
    receiver = Receiver(broker, run_startup=False)
    async for message in broker.listen():
        await receiver.callback(message)
        return
