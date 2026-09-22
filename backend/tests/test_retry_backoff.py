"""The wait between retries, measured (T11.2b).

The acceptance criterion this module exists for: *retries are backed off.*
T11.2a bounded them; this is the other half, and it cannot be checked by
reading configuration — `SmartRetryMiddleware` computed the right delay for
the whole of T11.2a and threw it away, so a test that asserted the number
would have passed against a queue that retried three times in ten
milliseconds. What is asserted here is the clock.

It takes a real worker and a real scheduler, in separate processes, because
the wait is produced by the two of them together: the worker files the retry
as a schedule, and the scheduler puts it back on the queue when it comes due.

Slow, like the crash test, and for the same reason — the behaviour is made of
processes and time rather than of code a unit test could call.
"""

import asyncio
import contextlib
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from redis.asyncio import Redis

from app.core.queue import RETRY_DELAY_SECONDS
from tests.database import TEST_REDIS_URL, emptied_redis
from tests.retry_worker import ATTEMPTS_KEY

BACKEND = Path(__file__).resolve().parent.parent

# What compose gives the scheduler, so what is measured here is what a
# deployment does rather than a friendlier version of it. The scheduler files
# a timed schedule under the minute it is due, so a poll taken in the minute
# before cannot see it — this is how late that can make a retry.
POLL_SECONDS = 5

# Two attempts is all it takes to measure a gap, and the second is the slowest
# thing here: the delay itself, plus up to one poll. Generous over that, since
# CI is slower than a laptop and a real failure trips the assertions below
# rather than this.
PATIENCE_SECONDS = 90


@pytest.fixture(autouse=True)
def empty_redis() -> None:
    """Skips the module when the stack is down, and clears the attempt list —
    a queue and its keys outlive a test by design."""

    async def flush() -> None:
        client = await emptied_redis()
        await client.aclose()

    asyncio.run(flush())


def test_a_failed_task_waits_before_it_is_tried_again() -> None:
    """The gap between the first attempt and the second is the configured delay.

    Before T11.2b this gap was milliseconds: the delay was handed to a schedule
    source that did not exist, and the broker ignored the label it fell back
    to — so a model that was briefly down burnt every attempt while it was
    still down, and the CV reached the HR as FAILED.
    """
    asyncio.run(_enqueue())

    processes = [_start("worker", "tests.retry_worker:build_broker"), _start_scheduler()]
    try:
        _wait_until(lambda: len(_attempts()) >= 2, "the task to be tried a second time", processes)
    finally:
        for process in processes:
            _terminate(process)

    first, second = _attempts()[:2]
    waited = second - first

    # Against the delay itself rather than a hardcoded number, so that changing
    # `RETRY_DELAY_SECONDS` moves the test with it. The lower bound is under
    # the delay only by enough to absorb clock slop; what it really has to be
    # is far above the milliseconds this used to take.
    assert waited >= RETRY_DELAY_SECONDS - 1, (
        f"the retry came back after {waited:.3f}s, which is not a wait of "
        f"{RETRY_DELAY_SECONDS}s — the delay is being discarded again"
    )
    # The upper bound catches the opposite mistake: a scheduler left on
    # taskiq's default of polling once a minute would still pass the assertion
    # above while making every retry up to a minute late.
    assert waited <= RETRY_DELAY_SECONDS + POLL_SECONDS + 5, (
        f"the retry took {waited:.3f}s, far longer than the {RETRY_DELAY_SECONDS}s "
        f"delay plus one {POLL_SECONDS}s poll — the scheduler is polling too slowly"
    )


def _start(subcommand: str, target: str, *flags: str) -> subprocess.Popen[bytes]:
    """A real process, started the way compose starts one."""
    environment = {
        **os.environ,
        "RETRY_TEST_REDIS_URL": TEST_REDIS_URL,
        "PYTHONPATH": str(BACKEND),
    }
    # The command is this file's own constants and this interpreter's path —
    # `flags` is never caller input, only what `_start_scheduler` passes.
    return subprocess.Popen(  # noqa: S603
        [
            # This interpreter, not whatever `taskiq` resolves to on PATH: the
            # subprocess must run against the same virtualenv as the test.
            sys.executable,
            "-m",
            "taskiq",
            subcommand,
            target,
            *flags,
        ],
        cwd=BACKEND,
        env=environment,
        stdout=subprocess.DEVNULL,
        # Kept, not discarded: a process that dies on startup otherwise shows
        # up only as a timeout with nothing to say why.
        stderr=subprocess.PIPE,
        # Its own process group: the worker CLI forks a child, so stopping it
        # means stopping the group, the way a container does.
        start_new_session=True,
    )


def _start_scheduler() -> subprocess.Popen[bytes]:
    """The scheduler, polling as often as the compose service does."""
    return _start(
        "scheduler", "tests.retry_worker:build_scheduler", f"--update-interval={POLL_SECONDS}"
    )


def _terminate(process: subprocess.Popen[bytes]) -> None:
    """Clean-up, not part of the test: leave nothing running whatever failed."""
    if process.poll() is None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=10)


def _wait_until(condition: "object", what: str, processes: list[subprocess.Popen[bytes]]) -> None:
    """Poll rather than sleep a fixed time: the machine decides how long
    starting a Python process takes, and a fixed wait is either flaky or slow."""
    deadline = time.monotonic() + PATIENCE_SECONDS
    while time.monotonic() < deadline:
        if condition():  # type: ignore[operator]
            return
        time.sleep(0.2)
    for process in processes:
        _terminate(process)
    complaints = "\n".join(_stderr(process) for process in processes)
    pytest.fail(
        f"waited {PATIENCE_SECONDS}s for {what}; attempts: {len(_attempts())}."
        f" Process stderr:\n{complaints}"
    )


def _stderr(process: subprocess.Popen[bytes]) -> str:
    """Whatever the process complained about, for a failure worth reading."""
    if process.stderr is None:
        return ""
    output: bytes = process.stderr.read()
    return output.decode(errors="replace")[-2000:]


def _attempts() -> list[float]:
    """The time each attempt began, in order."""

    async def read() -> list[float]:
        client = Redis.from_url(TEST_REDIS_URL, decode_responses=True)
        try:
            return [float(value) for value in await client.lrange(ATTEMPTS_KEY, 0, -1)]
        finally:
            await client.aclose()

    return asyncio.run(read())


async def _enqueue() -> None:
    """Put one task on the stream, with nothing listening yet."""
    from tests.retry_worker import build_broker

    broker = build_broker()
    try:
        await broker.startup()
        task = broker.find_task("always_failing_task")
        assert task is not None
        await task.kiq()
    finally:
        await broker.shutdown()
