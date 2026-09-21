"""The request body size limit.

What has to be true is not "an oversized request gets a 413" but "an oversized
request is never read", so most of these assert on a route that records whether
it ran at all. A limit that answers 413 *after* the multipart parser has spooled
the file to disk would pass a test written the lazy way and protect nothing.

The declared `Content-Length` is what decides it, so a test can say it is
enormous without sending anything — which is the same thing the limit is
counting on.
"""

import asyncio
from collections.abc import AsyncIterator
from http import HTTPStatus

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.types import Receive, Scope, Send

from app.core.config import Settings
from app.core.request_limits import MAX_REQUEST_BYTES, RequestSizeLimitMiddleware
from app.main import create_app

SMALL_LIMIT = 100


class RecordingApp:
    """An ASGI app that answers 200 and remembers whether it was reached."""

    def __init__(self) -> None:
        self.called = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self.called = True
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"read"})


def request(
    method: str,
    *,
    content: bytes | AsyncIterator[bytes] | None = None,
    headers: dict[str, str] | None = None,
    max_bytes: int = SMALL_LIMIT,
) -> tuple[httpx.Response, RecordingApp]:
    """One request through the middleware alone, and the app behind it."""
    recording = RecordingApp()
    middleware = RequestSizeLimitMiddleware(recording, max_bytes=max_bytes)

    async def send() -> httpx.Response:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=middleware), base_url="http://testserver"
        ) as client:
            return await client.request(method, "/anything", content=content, headers=headers)

    return asyncio.run(send()), recording


def test_a_request_over_the_limit_is_refused_without_being_read() -> None:
    """The point of the whole module. `Content-Length` says it is too big, so
    nothing behind this ever sees the request."""
    response, app = request("POST", content=b"x" * (SMALL_LIMIT + 1))

    assert response.status_code == HTTPStatus.CONTENT_TOO_LARGE
    assert app.called is False


def test_a_request_at_the_limit_is_let_through() -> None:
    """The boundary is inclusive, so a client told "the limit is N" can send N."""
    response, app = request("POST", content=b"x" * SMALL_LIMIT)

    assert response.status_code == HTTPStatus.OK
    assert app.called is True


def test_a_body_of_unknown_length_is_refused_rather_than_counted() -> None:
    """A chunked request cannot be checked in advance, and counting it as it
    arrives would mean refusing it after the app is already reading. Nothing in
    V1 sends one, so it is turned away at the door."""

    async def chunks() -> AsyncIterator[bytes]:
        yield b"anything at all"

    response, app = request("POST", content=chunks())

    assert response.status_code == HTTPStatus.LENGTH_REQUIRED
    assert app.called is False


def test_a_content_length_that_is_not_a_number_is_refused() -> None:
    """A header that cannot be parsed is a client to argue with, not a request
    to wave through because the check did not apply."""
    response, app = request("POST", content=b"x", headers={"content-length": "not-a-number"})

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert app.called is False


def test_a_get_carries_no_body_and_is_left_alone() -> None:
    """The length rule applies to the methods that take a body. A GET has none
    to declare, and refusing it for that would break every read in the API."""
    response, app = request("GET")

    assert response.status_code == HTTPStatus.OK
    assert app.called is True


def test_the_limit_is_wired_into_the_real_app_and_answers_the_api_error_shape() -> None:
    """Through `create_app`, because the wiring is the part that can be missing —
    and a refusal has to look like every other error this API sends, or a client
    that handles errors generically breaks on this one.

    `Content-Length` is set by hand rather than by sending ten megabytes: the
    middleware trusts the declared length, which is exactly what makes it cheap.
    """
    client = TestClient(create_app(Settings()))

    response = client.post(
        "/jobs", content=b"", headers={"content-length": str(MAX_REQUEST_BYTES + 1)}
    )

    assert response.status_code == HTTPStatus.CONTENT_TOO_LARGE
    assert response.headers["content-type"] == "application/problem+json"
    problem = response.json()
    assert problem["code"] == "REQUEST_TOO_LARGE"
    assert problem["status"] == HTTPStatus.CONTENT_TOO_LARGE
    assert str(MAX_REQUEST_BYTES) in problem["detail"]
    assert problem["traceId"]


def test_an_unknown_path_is_refused_before_it_is_routed() -> None:
    """413 rather than 404: a body costs the same to receive whether or not the
    path it names exists, so the size check comes first."""
    client = TestClient(create_app(Settings()))

    response = client.post(
        "/no-such-endpoint", content=b"", headers={"content-length": str(MAX_REQUEST_BYTES + 1)}
    )

    assert response.status_code == HTTPStatus.CONTENT_TOO_LARGE


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH"])
def test_every_method_that_takes_a_body_is_covered(method: str) -> None:
    """A limit that only applied to POST would be one PUT away from useless."""
    response, app = request(method, content=b"x" * (SMALL_LIMIT + 1))

    assert response.status_code == HTTPStatus.CONTENT_TOO_LARGE
    assert app.called is False
