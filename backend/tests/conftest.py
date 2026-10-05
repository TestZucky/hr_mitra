import io
import json
import logging
import os
from typing import Any

from app.core.logs import JsonFormatter

# The suite supplies its own configuration and **overwrites** anything the
# developer has exported, rather than deferring to it. `setdefault` looked like
# the polite choice and was not: a shell with SECRET_KEY exported, to run
# alembic, say, silently changed what the tests signed with, and four of them
# failed for a reason that had nothing to do with the code.
#
# The escape hatches are TEST_DATABASE_URL and TEST_REDIS_URL in
# `tests/database.py`. They point the database-backed tests somewhere else
# without changing what the rest of the suite believes about the world.
os.environ.update(
    {
        # No default in `Settings`, and nothing here connects to it: the tests
        # that exercise the database fake the session, or point at an
        # unreachable address on purpose.
        "DATABASE_URL": "postgresql+asyncpg://test:test@127.0.0.1:5432/hr_mitra_test",
        # A URL so `Settings()` validates, on a port the compose stack does not
        # publish, so nothing can reach a real instance.
        "REDIS_URL": "redis://127.0.0.1:6379/9",
        # A test that signs with the real key is a test that mints real links.
        "SECRET_KEY": "a-secret-key-for-tests-only-long-enough",
        "PUBLIC_BASE_URL": "https://testserver",
        # Supplied by a developer's own `.env` rather than by an export, which
        # is the other way the environment used to leak in: `DOCS_ENABLED=true`
        # there made a test asserting the schema is unpublished fail on one
        # machine and pass on another.
        "DOCS_ENABLED": "false",
        "LOG_LEVEL": "INFO",
        # A bucket of its own, in the emulator the compose stack publishes, and
        # never the dev one someone is uploading to by hand. Only `test_storage.py`
        # reaches it, everywhere else `create_app` builds a client and no test
        # asks it for anything, which costs one object and no connection.
        "STORAGE_BUCKET": "hr-mitra-test",
        "STORAGE_API_ENDPOINT": "http://127.0.0.1:14443",
        "STORAGE_PUBLIC_ENDPOINT": "http://localhost:14443",
        "STORAGE_SIGNER": "dev-key",
        # No origins, so the suite exercises the app as it is without CORS. The
        # tests that are about CORS build their own `Settings` with origins in
        # it, which is also the only way to prove the wiring is conditional.
        "CORS_ALLOWED_ORIGINS": "",
        # Pinned, so a developer's own generous dev value cannot change what
        # the signup rate-limit test means. Same reason as everything else
        # here: the suite supplies its own configuration.
        "SIGNUP_MAX_ATTEMPTS": "5",
        # Pinned low, and for the same reason: the allowance test has to be
        # able to exhaust it in a handful of uploads, and a developer's own
        # generous value would make it pass without proving anything. Every
        # other module here uploads fewer than this.
        "FREE_CV_ALLOWANCE": "5",
        # Pinned high: the paging tests open more than a page of openings for
        # one HR. The test of the limit itself lowers it for its own app.
        "FREE_JOB_ALLOWANCE": "100",
        # The free plan's own number; no module sends more than this.
        "FREE_INTERVIEW_ALLOWANCE": "5",
        # `prod` is the default, and its guards would refuse a suite that turns
        # docs on or raises the log level. The tests that do exercise those
        # guards set APP_ENV themselves with `monkeypatch`, which still works,
        # it restores the value afterwards rather than leaking it.
        # Off, so the modules that sign in to test something else need only
        # the password. `test_auth_new_device.py` turns it on for its own app.
        "NEW_DEVICE_CODE": "false",
        "APP_ENV": "test",
    }
)


def capture_logs() -> io.StringIO:
    """Points the handler that `create_app` configured at a buffer instead of stdout."""
    handler = next(
        handler
        for handler in logging.getLogger().handlers
        if isinstance(handler, logging.StreamHandler)
        and isinstance(handler.formatter, JsonFormatter)
    )
    buffer = io.StringIO()
    handler.setStream(buffer)
    return buffer


def log_lines(log_output: io.StringIO) -> list[dict[str, Any]]:
    lines = [json.loads(line) for line in log_output.getvalue().splitlines()]
    return [line for line in lines if line["logger"] != "httpx"]  # the test client's own logs
