"""The CORS allow-list — the thing without which the frontend cannot make a
single call.

What matters is not that a header appears somewhere, but *which* responses carry
it. A browser discards a response with no `Access-Control-Allow-Origin` and
reports a network failure, so a refusal that reaches the user without these
headers reaches them as "something went wrong" rather than as the reason.
"""

from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppEnv, ConfigurationError, Settings, load_settings
from app.core.request_limits import MAX_REQUEST_BYTES
from app.main import create_app

ALLOWED = "http://localhost:13000"
STRANGER = "https://not-our-frontend.example"


def client(*origins: str) -> TestClient:
    return TestClient(create_app(Settings(app_env=AppEnv.TEST, cors_allowed_origins=list(origins))))


def test_a_listed_origin_is_allowed_and_may_send_the_session_cookie() -> None:
    """Both headers or nothing: without `allow-credentials` the browser sends the
    request and then throws the response away, which looks exactly like the API
    being down."""
    response = client(ALLOWED).get("/health/live", headers={"Origin": ALLOWED})

    assert response.status_code == HTTPStatus.OK
    assert response.headers["access-control-allow-origin"] == ALLOWED
    assert response.headers["access-control-allow-credentials"] == "true"


def test_an_origin_nobody_listed_gets_no_headers() -> None:
    """The response still happens — CORS is enforced by the browser, not by us —
    but without the header the browser refuses to hand it to the page."""
    response = client(ALLOWED).get("/health/live", headers={"Origin": STRANGER})

    assert "access-control-allow-origin" not in response.headers


def test_a_preflight_is_answered_for_the_methods_the_api_uses() -> None:
    """`PUT` is the JD upload, and a preflight that does not name it means the
    upload never leaves the browser."""
    response = client(ALLOWED).options(
        "/jobs/x/jd",
        headers={
            "Origin": ALLOWED,
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == HTTPStatus.OK
    assert response.headers["access-control-allow-origin"] == ALLOWED
    assert "PUT" in response.headers["access-control-allow-methods"]


def test_the_trace_id_is_readable_by_the_page() -> None:
    """A cross-origin caller cannot see a response header unless it is exposed,
    and the trace ID is the one thing a support conversation needs."""
    response = client(ALLOWED).get("/health/live", headers={"Origin": ALLOWED})

    assert "X-Trace-Id" in response.headers["access-control-expose-headers"]


def test_a_refusal_from_the_middleware_above_still_carries_the_headers() -> None:
    """The reason CORS is the outermost layer. This 413 is written by the size
    limit, which never reaches the application — inside CORS it would arrive at
    the browser as an opaque network error, and the upload screen could not say
    the file was too big.
    """
    response = client(ALLOWED).post(
        "/jobs",
        content=b"",
        headers={"Origin": ALLOWED, "content-length": str(MAX_REQUEST_BYTES + 1)},
    )

    assert response.status_code == HTTPStatus.CONTENT_TOO_LARGE
    assert response.headers["access-control-allow-origin"] == ALLOWED


def test_no_origins_configured_means_no_cors_at_all() -> None:
    """The default, and what the rest of this suite runs against. An environment
    that forgets to configure one gets a frontend that cannot reach it — not an
    API that anything may call."""
    response = client().get("/health/live", headers={"Origin": ALLOWED})

    assert response.status_code == HTTPStatus.OK
    assert "access-control-allow-origin" not in response.headers


def test_both_spellings_of_a_loopback_origin_have_to_be_listed() -> None:
    """`localhost` and `127.0.0.1` are **different origins** to a browser, and
    both are normal to type into one.

    Leaving one out does not fail visibly: the request is refused by the browser,
    the app can only report that the server could not be reached, and the API log
    shows nothing at all for the request that was never sent. This cost a real
    debugging session.
    """
    listed = client(ALLOWED).options(
        "/auth/register",
        headers={"Origin": ALLOWED, "Access-Control-Request-Method": "POST"},
    )
    assert listed.headers["access-control-allow-origin"] == ALLOWED

    other_spelling = client(ALLOWED).options(
        "/auth/register",
        headers={
            "Origin": "http://127.0.0.1:13000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in other_spelling.headers


def test_a_wildcard_is_refused_in_every_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Not a prod-only guard. `*` is invalid alongside credentials, and every
    request here carries a session cookie — so it is not a laxer setting, it is
    one that does not work. A laptop that accepts any origin is also a laptop
    whose bugs nobody else can reproduce."""
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")

    with pytest.raises(ConfigurationError) as excinfo:
        load_settings()

    assert "CORS_ALLOWED_ORIGINS" in str(excinfo.value)


def test_origins_are_read_as_a_comma_separated_list(monkeypatch: pytest.MonkeyPatch) -> None:
    """The form a `.env` file and a Cloud Run variable both use. A list-typed
    setting is JSON-decoded before any validator runs unless it opts out, which
    is the trap this covers."""
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", f"{ALLOWED}, http://localhost:5173")

    assert load_settings().cors_allowed_origins == [ALLOWED, "http://localhost:5173"]
