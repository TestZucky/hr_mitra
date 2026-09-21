import io
import json
import logging
import os
from typing import Any

from app.core.logs import JsonFormatter

# DATABASE_URL has no default, so every `Settings()` in the suite needs one.
# Setting it here rather than relying on a local `.env` keeps the suite the same
# on every machine and in CI — and an environment variable wins over `.env`, so
# a developer's own database cannot be picked up by accident. Nothing connects
# to it: the tests that exercise the database fake the session, or point at an
# unreachable address on purpose.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@127.0.0.1:5432/hr_mitra_test")

# Same again for Redis: a URL so that `Settings()` validates, on a port the
# compose stack does not publish so that nothing can reach a real instance. The
# tests that need Redis use `TEST_REDIS_URL` from `tests/database.py` instead.
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/9")

# The verification links need a signing secret and a front door to point at.
# Both are required with no default, so the suite supplies its own rather than
# borrowing a developer's — a test that signs with the real key is a test that
# mints real links.
os.environ.setdefault("SECRET_KEY", "a-secret-key-for-tests-only-long-enough")
os.environ.setdefault("PUBLIC_BASE_URL", "https://testserver")

# APP_ENV defaults to prod, whose guards would refuse a suite that turns docs on
# or raises the log level. The tests that do exercise those guards set APP_ENV
# themselves, so this is the baseline every other test runs under.
os.environ.setdefault("APP_ENV", "test")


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
