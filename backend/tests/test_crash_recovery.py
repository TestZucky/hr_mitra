"""A worker killed mid-task, and what happens to the task (T11.3).

The acceptance criterion this module exists for: *a worker killed mid-job
leaves that job retried once and completed, not duplicated.* Nothing short of
killing a real process shows that, so this starts the worker as a subprocess
and sends it SIGKILL — which, unlike SIGTERM, gives it no chance to tidy up,
exactly as a machine disappearing would not.

The slowest tests in the suite by some way. They earn it: this is the promise
the whole queue exists to make, and it is made by Redis and a configuration
value rather than by any code a unit test could reach.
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

from tests.crash_worker import COMPLETIONS_KEY, STARTS_KEY, WORK_SECONDS
from tests.database import TEST_REDIS_URL, emptied_redis

BACKEND = Path(__file__).resolve().parent.parent

# Generous: the second worker only picks the message up once it has been idle
# past the reclaim window, and CI is slower than a laptop. A real failure trips
# the assertions below, not this.
PATIENCE_SECONDS = 60


@pytest.fixture(autouse=True)
def empty_redis() -> None:
    """Skips the module when the stack is down, and clears the counters — a
    queue and its counters outlive a test by design."""

    async def flush() -> None:
        client = await emptied_redis()
        await client.aclose()

    asyncio.run(flush())


def test_a_worker_killed_mid_task_leaves_it_to_be_finished_once() -> None:
    """Started twice, finished once.

    The first worker dies inside the task, so it never acknowledges its
    message; the stream hands that message to the second worker once it has
    been idle long enough, and *that* run completes. Two starts is the retry.
    One completion is what "not duplicated" means.
    """
    asyncio.run(_enqueue())

    first = _start_worker()
    try:
        _wait_until(lambda: _counter(STARTS_KEY) == 1, "the first worker to pick the task up")
        # SIGKILL, not SIGTERM: a graceful stop would finish the task, which is
        # the opposite of what is being tested.
        #
        # **The whole process group, not just the process.** taskiq's CLI forks
        # a child and the task runs in *that*, so killing the parent alone
        # leaves an orphan which carries on and finishes the work — which is
        # exactly what this test caught the first time it ran. A container
        # dying takes every process in it, and so does this.
        _kill_group(first)
    finally:
        _terminate(first)

    assert _counter(COMPLETIONS_KEY) == 0, "the task must not have finished before it was killed"

    second = _start_worker()
    try:
        _wait_until(
            lambda: _counter(COMPLETIONS_KEY) == 1,
            "the second worker to reclaim the abandoned task and finish it",
        )
    except BaseException:
        _terminate(second)
        pytest.fail(f"second worker never reclaimed the task. Its stderr:\n{_stderr(second)}")
    finally:
        _terminate(second)

    assert _counter(STARTS_KEY) == 2, "started once by each worker — that is the retry"
    assert _counter(COMPLETIONS_KEY) == 1, "finished once — the CV is not screened twice"


def _start_worker() -> subprocess.Popen[bytes]:
    """A real worker process, the way compose runs one."""
    environment = {
        **os.environ,
        "CRASH_TEST_REDIS_URL": TEST_REDIS_URL,
        "PYTHONPATH": str(BACKEND),
    }
    return subprocess.Popen(
        [
            # This interpreter, not whatever `taskiq` resolves to on PATH: the
            # subprocess must run against the same virtualenv as the test.
            sys.executable,
            "-m",
            "taskiq",
            "worker",
            "tests.crash_worker:build_broker",
            "--workers=1",
            "--max-async-tasks=1",
        ],
        cwd=BACKEND,
        env=environment,
        stdout=subprocess.DEVNULL,
        # Kept, not discarded: the first version of this test failed because
        # the worker's listen loop was raising on startup, and with stderr
        # thrown away there was nothing to say so — only a timeout.
        stderr=subprocess.PIPE,
        # Its own process group, so the whole worker — parent and forked
        # child — can be killed as one, the way a container is.
        start_new_session=True,
    )


def _kill_group(worker: subprocess.Popen[bytes]) -> None:
    """Kill the worker and everything it forked, without warning."""
    os.killpg(os.getpgid(worker.pid), signal.SIGKILL)
    worker.wait(timeout=10)


def _terminate(worker: subprocess.Popen[bytes]) -> None:
    """Clean-up, not part of the test: leave nothing running whatever failed."""
    if worker.poll() is None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(os.getpgid(worker.pid), signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            worker.wait(timeout=10)


def _wait_until(condition: "object", what: str) -> None:
    """Poll rather than sleep a fixed time: the machine decides how long
    starting a Python process takes, and a fixed wait is either flaky or slow."""
    deadline = time.monotonic() + PATIENCE_SECONDS
    while time.monotonic() < deadline:
        if condition():  # type: ignore[operator]
            return
        time.sleep(0.2)
    pytest.fail(f"waited {PATIENCE_SECONDS}s for {what}; counters: {_counters()}")


def _stderr(worker: subprocess.Popen[bytes]) -> str:
    """Whatever the worker complained about, for a failure message worth reading."""
    if worker.stderr is None:
        return ""
    output: bytes = worker.stderr.read()
    return output.decode(errors="replace")[-2000:]


def _counter(key: str) -> int:
    async def read() -> int:
        client = Redis.from_url(TEST_REDIS_URL, decode_responses=True)
        try:
            return int(await client.get(key) or 0)
        finally:
            await client.aclose()

    return asyncio.run(read())


def _counters() -> str:
    return f"starts={_counter(STARTS_KEY)} completions={_counter(COMPLETIONS_KEY)}"


async def _enqueue() -> None:
    """Put one task on the stream, with nothing listening yet."""
    from tests.crash_worker import build_broker

    broker = build_broker()
    try:
        await broker.startup()
        task = broker.find_task("slow_task")
        assert task is not None
        await task.kiq()
    finally:
        await broker.shutdown()


def test_the_work_is_slow_enough_to_be_interrupted() -> None:
    """Guards the test above from becoming a test of nothing: if the task ever
    became fast, the kill would land after it had finished and "started twice,
    finished once" would stop meaning anything."""
    assert WORK_SECONDS >= 2
