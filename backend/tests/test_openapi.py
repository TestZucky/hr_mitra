"""What the published schema promises about errors.

A schema that describes a body the server never sends is worse than none: a
client generated from it compiles, and then breaks on the first 401.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.openapi import PROBLEM_MEDIA_TYPE
from app.main import create_app


@pytest.fixture(scope="module")
def schema() -> dict[str, Any]:
    response = TestClient(create_app(Settings(docs_enabled=True))).get("/openapi.json")
    assert response.status_code == 200
    published: dict[str, Any] = response.json()
    return published


def _error_content(schema: dict[str, Any], path: str, method: str, status: str) -> dict[str, Any]:
    content: dict[str, Any] = schema["paths"][path][method]["responses"][status]["content"]
    return content


def test_the_default_validation_error_shape_is_gone(schema: dict[str, Any]) -> None:
    """FastAPI documents a 422 as its own `HTTPValidationError` over
    `application/json`. This API has never sent that."""
    content = _error_content(schema, "/jobs", "post", "422")

    assert list(content) == [PROBLEM_MEDIA_TYPE]
    assert content[PROBLEM_MEDIA_TYPE]["schema"]["$ref"].endswith("/Problem")
    assert "HTTPValidationError" not in str(schema)


def test_the_problem_shape_matches_what_the_handler_builds(schema: dict[str, Any]) -> None:
    """If these drift, the schema is a lie that compiles."""
    problem = schema["components"]["schemas"]["Problem"]

    assert set(problem["properties"]) == {
        "type",
        "title",
        "status",
        "instance",
        "code",
        "detail",
        "errors",
        "traceId",
    }
    assert set(problem["required"]) == {"title", "status", "instance", "code"}


@pytest.mark.parametrize(
    ("path", "method", "status"),
    [
        ("/jobs", "post", "401"),
        ("/jobs", "post", "403"),
        ("/jobs/{job_id}", "get", "404"),
        ("/auth/login", "post", "429"),
        ("/auth/login", "post", "503"),
        ("/auth/me", "get", "401"),
    ],
    ids=[
        "create signed out",
        "create unverified",
        "someone else's job",
        "rate limited",
        "redis down",
        "me signed out",
    ],
)
def test_each_way_an_endpoint_refuses_is_documented(
    schema: dict[str, Any], path: str, method: str, status: str
) -> None:
    """Undocumented refusals are the ones a client handles by crashing."""
    content = _error_content(schema, path, method, status)

    assert list(content) == [PROBLEM_MEDIA_TYPE]


def test_the_schema_is_not_published_unless_docs_are_on() -> None:
    """`DOCS_ENABLED` is off by default and refused in prod: the schema is a
    map of the API, and prod does not hand those out."""
    response = TestClient(create_app(Settings(docs_enabled=False))).get("/openapi.json")

    assert response.status_code == 404
