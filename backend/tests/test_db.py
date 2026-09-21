import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Self

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import ConfigurationError, Settings, load_settings
from app.core.db import db_session
from app.main import create_app

# Nothing listens on port 1, so connecting fails immediately rather than
# waiting out the connect timeout.
UNREACHABLE_DATABASE = "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/hr_mitra"


class RecordingSession:
    """Stands in for `AsyncSession`, recording only what the request boundary does to it."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        self.calls.append("close")

    async def commit(self) -> None:
        self.calls.append("commit")

    async def rollback(self) -> None:
        self.calls.append("rollback")


def request_using(session: RecordingSession) -> Request:
    app = FastAPI()
    app.state.db_session_factory = lambda: session
    return Request({"type": "http", "app": app})


async def run_request(session: RecordingSession, *, fails: bool) -> None:
    """Drive the dependency the way FastAPI does — as an async context manager."""
    async with asynccontextmanager(db_session)(request_using(session)):
        if fails:
            raise RuntimeError("the route handler failed")


def test_the_session_is_committed_when_the_request_succeeds() -> None:
    session = RecordingSession()

    asyncio.run(run_request(session, fails=False))

    assert session.calls == ["commit", "close"]


def test_the_session_is_rolled_back_when_the_request_fails() -> None:
    session = RecordingSession()

    with pytest.raises(RuntimeError):
        asyncio.run(run_request(session, fails=True))

    # Rolled back, never committed: a failed request leaves nothing half-written,
    # and the error still reaches the handler that turns it into a response.
    assert session.calls == ["rollback", "close"]


def test_readiness_fails_while_the_database_is_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", UNREACHABLE_DATABASE)

    response = TestClient(create_app(load_settings())).get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "failed"


def test_liveness_still_passes_while_the_database_is_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A database blip must not make every instance look dead and get restarted."""
    monkeypatch.setenv("DATABASE_URL", UNREACHABLE_DATABASE)

    response = TestClient(create_app(load_settings())).get("/health/live")

    assert response.status_code == 200


def test_the_connection_pool_is_closed_when_the_app_shuts_down() -> None:
    app = create_app(Settings())
    engine: AsyncEngine = app.state.db_engine
    pool_before_shutdown = engine.pool

    with TestClient(app):
        pass

    # dispose() replaces the pool rather than emptying it, so a new pool object
    # is the observable sign that the old one was closed.
    assert engine.pool is not pool_before_shutdown


def test_a_synchronous_driver_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """`postgresql://` would work until the first query, then block the event loop."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://hr_mitra:pw@127.0.0.1:5432/hr_mitra")

    with pytest.raises(ConfigurationError) as excinfo:
        load_settings()

    assert "DATABASE_URL" in str(excinfo.value)
    assert "postgresql+asyncpg" in str(excinfo.value)


def test_a_missing_database_url_stops_the_boot(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DATABASE_URL")
    # Settings also reads `.env` from the working directory, so run somewhere
    # that has none — otherwise this passes or fails depending on whether the
    # developer happens to have one.
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ConfigurationError) as excinfo:
        load_settings()

    assert "DATABASE_URL" in str(excinfo.value)
