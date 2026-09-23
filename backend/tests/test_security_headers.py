"""The headers every response carries, and the two that are conditional (T29.1a).

What is worth protecting is not the spelling of the policy — that is a constant,
and a test asserting a constant contains what it contains proves nothing. It is
**which responses get one**: the paths nothing routed, and the errors refused
before the application saw them. Those are the responses a per-route
implementation would miss, and a browser is as willing to render one of those as
any other.
"""

import asyncio
from collections.abc import AsyncIterator
from http import HTTPStatus

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.core.config import AppEnv, Settings, prod_violations
from app.core.security_headers import CONTENT_SECURITY_POLICY, STRICT_TRANSPORT_SECURITY
from app.main import create_app

# Compared lowercase throughout: HTTP header names are case-insensitive and
# `httpx` normalises them, so asserting on `X-Content-Type-Options` passes or
# fails on the spelling rather than on the header being there.
ALWAYS = ("x-content-type-options", "referrer-policy", "permissions-policy")


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": AppEnv.TEST,
        "database_url": "postgresql+asyncpg://u:p@localhost:5432/db",
        "redis_url": "redis://localhost:6379/0",
        "secret_key": "a" * 32,
        "public_base_url": "https://app.test",
        "storage_bucket": "bucket",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


async def _request(method: str, path: str, content: object = None, **overrides: object) -> Response:
    app = create_app(_settings(**overrides))
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://testserver"
    ) as client:
        return await client.request(method, path, content=content)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "path",
    [
        "/health/live",
        # Nothing routes this, so the answer is Starlette's own 404 — a path
        # nobody wrote a handler for is exactly where a per-route header is not.
        "/not-a-route",
    ],
)
def test_every_response_is_policed_including_the_ones_nothing_routed(path: str) -> None:
    response = asyncio.run(_request("GET", path))

    assert response.status_code in {HTTPStatus.OK, HTTPStatus.NOT_FOUND}
    for header in ALWAYS:
        assert header in response.headers, header
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY


def test_a_request_refused_before_the_app_saw_it_is_policed_too() -> None:
    """**The reason this middleware is the outermost one.** A body with no
    `Content-Length` is refused by `RequestSizeLimitMiddleware`, which writes
    its own response without routing — so this 411 never reaches a handler, and
    anything added further in would not be on it.
    """

    async def chunked() -> AsyncIterator[bytes]:
        yield b"{}"

    # An async body has no length until it has been read, so `httpx` sends it
    # chunked — which is the shape `RequestSizeLimitMiddleware` refuses,
    # because a size it cannot know in advance is one it cannot enforce.
    response = asyncio.run(_request("POST", "/auth/login", content=chunked()))

    assert response.status_code == HTTPStatus.LENGTH_REQUIRED
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY
    for header in ALWAYS:
        assert header in response.headers, header


def test_the_docs_are_the_one_page_without_a_policy() -> None:
    """Swagger UI loads its script and stylesheet from a CDN, so
    `default-src 'none'` would serve a blank page with a console full of
    violations. Only the CSP is dropped — the rest still apply."""
    response = asyncio.run(_request("GET", "/docs", docs_enabled=True))

    assert response.status_code == HTTPStatus.OK
    assert "content-security-policy" not in response.headers
    for header in ALWAYS:
        assert header in response.headers, header


def test_the_docs_path_is_not_a_way_out_of_the_policy_where_there_are_no_docs() -> None:
    """The exemption is handed to the middleware only when the docs are on, so
    an environment that refuses them — prod — carries no path exemption at all.
    `/docs` is then a 404 like any other unknown path, and policed like one."""
    response = asyncio.run(_request("GET", "/docs", docs_enabled=False))

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY


def test_hsts_is_sent_only_when_the_setting_says_so() -> None:
    on = asyncio.run(_request("GET", "/health/live", hsts_enabled=True))
    off = asyncio.run(_request("GET", "/health/live", hsts_enabled=False))

    assert on.headers["strict-transport-security"] == STRICT_TRANSPORT_SECURITY
    assert "strict-transport-security" not in off.headers


def test_prod_refuses_to_boot_without_hsts() -> None:
    """The reason the header is a setting rather than a constant: an
    environment can turn it off, so something has to stop prod being the
    environment that did."""
    assert any(
        "HSTS_ENABLED" in problem
        for problem in prod_violations(_settings(app_env=AppEnv.PROD, hsts_enabled=False))
    )
