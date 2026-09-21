import pytest
from fastapi.testclient import TestClient

from app.core.config import AppEnv, Settings
from app.main import create_app
from tests.conftest import capture_logs, log_lines


@pytest.mark.parametrize(("docs_enabled", "expected_status"), [(False, 404), (True, 200)])
def test_api_docs_are_only_served_when_enabled(docs_enabled: bool, expected_status: int) -> None:
    client = TestClient(create_app(Settings(docs_enabled=docs_enabled)))

    assert client.get("/docs").status_code == expected_status
    assert client.get("/openapi.json").status_code == expected_status


def test_the_startup_line_names_the_environment() -> None:
    """The fastest way to catch a deploy that took the wrong configuration, and
    what tells you whether the data you are looking at is real."""
    app = create_app(Settings(app_env=AppEnv.DEV))
    log_output = capture_logs()

    with TestClient(app):
        pass

    started = next(line for line in log_lines(log_output) if line["event"] == "service.started")
    assert started["environment"] == "dev"
