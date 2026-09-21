import io

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import Settings
from app.core.errors import ConflictError
from app.main import create_app
from tests.conftest import capture_logs, log_lines


class Salary(BaseModel):
    minimum: int
    maximum: int


@pytest.fixture
def client() -> TestClient:
    app = create_app(Settings())

    @app.post("/jobs/{job_id}/close")
    def close_job(job_id: str) -> None:
        raise ConflictError("This job is already closed.", code="JOB_CLOSED")

    @app.post("/salaries")
    def create_salary(salary: Salary) -> Salary:
        return salary

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("connection to db-internal-7:5432 refused")

    return TestClient(app)


@pytest.fixture
def log_output(client: TestClient) -> io.StringIO:
    return capture_logs()


def test_app_error_becomes_a_problem_response(client: TestClient) -> None:
    response = client.post("/jobs/j_1/close")

    assert response.status_code == 409
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "type": "about:blank",
        "title": "Conflict",
        "status": 409,
        "detail": "This job is already closed.",
        "instance": "/jobs/j_1/close",
        "code": "JOB_CLOSED",
        "traceId": response.headers["X-Trace-Id"],
    }


def test_invalid_request_lists_field_errors_without_echoing_input(client: TestClient) -> None:
    response = client.post("/salaries", json={"minimum": "s3cret-input"})

    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert {error["field"] for error in body["errors"]} == {"minimum", "maximum"}
    assert all(error["message"] for error in body["errors"])
    assert "s3cret-input" not in response.text


def test_framework_errors_use_the_same_shape(client: TestClient) -> None:
    missing = client.get("/nope")
    wrong_method = client.get("/salaries")

    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"
    assert wrong_method.status_code == 405
    assert wrong_method.json()["code"] == "METHOD_NOT_ALLOWED"
    assert wrong_method.headers["allow"] == "POST"
    assert wrong_method.headers["content-type"] == "application/problem+json"


def test_unhandled_error_is_a_generic_500_logged_once_with_its_stack(
    client: TestClient, log_output: io.StringIO
) -> None:
    response = client.get("/boom")

    assert response.status_code == 500
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert body["traceId"] == response.headers["X-Trace-Id"]
    assert "db-internal-7" not in response.text

    error_lines = [line for line in log_lines(log_output) if line["level"] == "error"]
    assert len(error_lines) == 1
    assert error_lines[0]["traceId"] == body["traceId"]
    assert error_lines[0]["err"]["type"] == "RuntimeError"
    assert "db-internal-7" in error_lines[0]["err"]["stack"]
