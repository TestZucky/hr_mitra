import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.parametrize(("docs_enabled", "expected_status"), [(False, 404), (True, 200)])
def test_api_docs_are_only_served_when_enabled(docs_enabled: bool, expected_status: int) -> None:
    client = TestClient(create_app(Settings(docs_enabled=docs_enabled)))

    assert client.get("/docs").status_code == expected_status
    assert client.get("/openapi.json").status_code == expected_status
