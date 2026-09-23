"""Who a request is counted against, once something is in front (D11).

Every rate limit and every audit row keys off this. Behind a proxy the peer
address is the proxy, so all of them would share one bucket — and reading the
header instead, without asking who sent it, hands the key to the caller. The
two failures are opposite and this is the one line that decides between them.
"""

import asyncio
from http import HTTPStatus

import pytest
from fastapi import Request
from httpx import ASGITransport, AsyncClient

from app.core.config import AppEnv, ConfigurationError, Settings, load_settings
from app.core.http import FORWARDED_FOR, client_ip
from app.main import create_app

BEHIND = "203.0.113.9"
PROXY_NET = "10.1.0.0/16"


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


async def _seen_by_the_app(*, peer: str, header: str | None, **overrides: object) -> str:
    """What `client_ip` returns for a request arriving from `peer`.

    Through a real app and a real request rather than a constructed one: the
    peer address is set by the transport, which is the part being reasoned
    about.
    """
    app = create_app(_settings(**overrides))

    @app.get("/who")
    async def answer(request: Request) -> dict[str, str]:
        return {"ip": client_ip(request)}

    headers = {FORWARDED_FOR: header} if header is not None else {}
    async with AsyncClient(
        transport=ASGITransport(app=app, client=(peer, 1234)), base_url="https://testserver"
    ) as client:
        response = await client.get("/who", headers=headers)
        assert response.status_code == HTTPStatus.OK
        return response.json()["ip"]


def test_with_no_proxy_configured_the_header_is_ignored() -> None:
    """The default, and what this did before D11. A header nobody vouched for
    is whatever the caller typed."""
    seen = asyncio.run(_seen_by_the_app(peer="198.51.100.4", header=BEHIND))

    assert seen == "198.51.100.4"


def test_a_trusted_proxy_is_believed() -> None:
    seen = asyncio.run(
        _seen_by_the_app(peer="10.1.0.5", header=BEHIND, trusted_proxy_cidrs=[PROXY_NET])
    )

    assert seen == BEHIND


def test_the_header_is_not_believed_from_anyone_else() -> None:
    """**The whole point.** With a proxy configured, a caller who reaches the
    API directly can still send this header — and must not be able to choose
    the bucket their own rate limit is counted in."""
    seen = asyncio.run(
        _seen_by_the_app(peer="198.51.100.4", header=BEHIND, trusted_proxy_cidrs=[PROXY_NET])
    )

    assert seen == "198.51.100.4"


def test_a_trusted_proxy_that_sends_nothing_falls_back_to_itself() -> None:
    """A proxy that forgets the header should collapse everyone into one
    bucket, not into a blank key that matches every other blank key."""
    seen = asyncio.run(
        _seen_by_the_app(peer="10.1.0.5", header=None, trusted_proxy_cidrs=[PROXY_NET])
    )

    assert seen == "10.1.0.5"


def test_a_misconfigured_network_stops_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    """Silently trusting nobody is the dangerous failure: every rate limit goes
    back to counting the proxy and nothing says so. Caught at startup, through
    `load_settings`, which is the path a deploy actually takes."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "not-a-network")

    with pytest.raises(ConfigurationError) as excinfo:
        load_settings()

    assert "not-a-network" in str(excinfo.value)
