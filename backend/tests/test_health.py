import asyncio
import io

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import health
from app.core.config import Settings
from app.core.health import add_readiness_check
from app.main import create_app
from tests.conftest import capture_logs, log_lines


async def passing() -> None:
    return None


async def failing() -> None:
    raise ConnectionError("password authentication failed for user hr_app")


async def hanging() -> None:
    await asyncio.sleep(60)


@pytest.fixture
def app() -> FastAPI:
    application = create_app(Settings())
    # `create_app` registers the real dependencies' checks. These tests are
    # about the endpoint, not about how many there happen to be, so they start
    # from none and add exactly the ones they mean to assert on.
    application.state.readiness_checks.clear()
    return application


def test_live_is_ok_even_when_a_dependency_is_down(app: FastAPI) -> None:
    add_readiness_check(app, "database", failing)

    response = TestClient(app).get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_is_ok_when_every_check_passes(app: FastAPI) -> None:
    add_readiness_check(app, "database", passing)

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok"}}


def test_ready_names_the_failed_check_but_only_logs_the_reason(app: FastAPI) -> None:
    add_readiness_check(app, "database", failing)
    add_readiness_check(app, "storage", passing)
    log_output = capture_logs()

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "checks": {"database": "failed", "storage": "ok"},
    }
    assert "password authentication" not in response.text
    (warning,) = log_lines(log_output)
    assert warning["level"] == "warning"
    assert warning["check"] == "database"
    assert "password authentication" in warning["err"]["message"]


def test_a_hung_dependency_fails_readiness_instead_of_hanging_it(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health, "READINESS_CHECK_TIMEOUT_SECONDS", 0.05)
    add_readiness_check(app, "database", hanging)

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "failed"}


def test_health_requests_stay_out_of_the_access_log(app: FastAPI) -> None:
    log_output: io.StringIO = capture_logs()
    client = TestClient(app)

    client.get("/health/live")
    client.get("/health/ready")
    client.get("/healthy-looking-but-not")

    assert [
        line["status"] for line in log_lines(log_output) if line.get("event") == "http.request"
    ] == [404]
