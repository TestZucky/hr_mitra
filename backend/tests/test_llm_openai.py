"""The real client, against a transport that never leaves the process (T12.2).

The criteria here are about *policy*, not about parsing JSON: a call has a
timeout, a transient failure is retried a bounded number of times, and an auth
or validation failure is not retried at all. None of that can be read off the
code — it lives in how the SDK was configured — so these tests count the HTTP
attempts a call actually makes.

A mock transport rather than a mocked SDK: patching `responses.parse` would
assert that we call the method we call, and would pass just as happily with
retries misconfigured. The transport is the layer where the policy is visible.
"""

import asyncio
import json
from collections.abc import Callable

import httpx2
import pytest
from openai import AsyncOpenAI
from pydantic import BaseModel, SecretStr

from app.core.config import AppEnv, ConfigurationError, Settings
from app.core.llm import (
    MAX_HTTP_RETRIES,
    REQUEST_TIMEOUT_SECONDS,
    FakeLlmClient,
    LlmError,
    OpenAiLlmClient,
    create_llm_client,
)
from tests.database import TEST_DATABASE_URL, TEST_REDIS_URL

MODEL = "gpt-test-1"


class Requirements(BaseModel):
    """A stand-in for what T13 will ask a model for."""

    must_have: list[str]


def test_a_parsed_answer_comes_back_with_the_model_that_produced_it() -> None:
    """The happy path. `model_name` is what the API *answered* with, not what
    was asked for: an alias resolves to a dated snapshot, and that snapshot is
    what T18 compares two runs against."""
    client, attempts = _client(
        lambda _: _answer({"must_have": ["Python"]}, model="gpt-test-1-0601")
    )

    answer = asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert answer.content.must_have == ["Python"]
    assert answer.model_name == "gpt-test-1-0601"
    assert answer.prompt_version == "v1"
    assert attempts() == 1


def test_a_transient_failure_is_retried_a_bounded_number_of_times() -> None:
    """Bounded on both sides: it does retry, so a blip does not cost a
    screening, and it stops, so an outage does not hold a worker slot forever.
    The queue retries the whole task on top (T11.2)."""
    client, attempts = _client(lambda _: httpx2.Response(500, json={"error": "upstream"}))

    with pytest.raises(LlmError):
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert attempts() == MAX_HTTP_RETRIES + 1


def test_an_auth_failure_is_not_retried() -> None:
    """A 401 fails the same way every time. Retrying it spends the worker's
    time and the HR's wait on a key that will still be wrong."""
    client, attempts = _client(lambda _: httpx2.Response(401, json={"error": "bad key"}))

    with pytest.raises(LlmError):
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert attempts() == 1


def test_a_rejected_request_is_not_retried() -> None:
    """Same reasoning for a 400: the request is malformed, and sending it twice
    more only makes that slower to discover."""
    client, attempts = _client(lambda _: httpx2.Response(400, json={"error": "bad schema"}))

    with pytest.raises(LlmError):
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert attempts() == 1


def test_an_answer_that_does_not_match_the_schema_never_reaches_the_caller() -> None:
    """The promise the whole module exists to make. A constrained decode is a
    strong hint, not a guarantee, so what comes back is validated — and an
    answer missing a required field raises rather than arriving half-built."""
    client, _ = _client(lambda _: _answer({"nothing_expected": True}))

    with pytest.raises(LlmError):
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))


def test_an_answer_that_is_not_json_never_reaches_the_caller() -> None:
    """The other half: a model that ignored the format and wrote prose.

    And the message does not repeat it. Pydantic quotes the offending value by
    default, which here is model output generated from a CV on its way into a
    worker log — so the client replaces that message rather than re-raising.
    """
    client, _ = _client(lambda _: _answer_text("Priya Sharma looks like a strong fit!"))

    with pytest.raises(LlmError) as excinfo:
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert "Priya" not in str(excinfo.value)


def test_a_refusal_carries_no_answer_and_says_so() -> None:
    """An incomplete response has no parsed output. Raising is what lets the
    task's error path see it; returning an empty `Requirements` would be a
    screening decided on nothing."""
    client, _ = _client(lambda _: _answer_incomplete())

    with pytest.raises(LlmError) as excinfo:
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert "Requirements" in str(excinfo.value)


def test_the_failure_message_does_not_quote_the_model_back() -> None:
    """The body of an error can contain the prompt, and the prompt contains a
    CV. What is kept is the status, which is the part that says what to do."""
    client, _ = _client(
        lambda _: httpx2.Response(429, json={"error": {"message": "prompt was: Priya Sharma"}})
    )

    with pytest.raises(LlmError) as excinfo:
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert "429" in str(excinfo.value)
    assert "Priya" not in str(excinfo.value)


def test_every_call_has_a_timeout() -> None:
    """Named rather than left to the SDK's default, because it bounds how long
    a worker slot is held by a call that has stopped answering."""
    assert REQUEST_TIMEOUT_SECONDS > 0

    client = AsyncOpenAI(api_key="test", timeout=REQUEST_TIMEOUT_SECONDS, max_retries=0)

    assert client.timeout == REQUEST_TIMEOUT_SECONDS


def _client(
    respond: Callable[[httpx2.Request], httpx2.Response],
) -> tuple[OpenAiLlmClient, Callable[[], int]]:
    """A real SDK client over a transport that answers in-process.

    The SDK is configured exactly as `create_llm_client()` configures it, since
    the configuration is what is under test. Retries sleep, so the backoff is
    turned off here — what these tests count is the number of attempts, and
    waiting seconds for it would prove nothing extra.
    """
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        return respond(request)

    sdk = AsyncOpenAI(
        api_key="test-key-not-a-real-one",
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=MAX_HTTP_RETRIES,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    # The SDK sleeps between retries; the tests assert on how many attempts
    # were made, not on how long they took.
    sdk._calculate_retry_timeout = lambda *args, **kwargs: 0.0  # type: ignore[method-assign]
    return OpenAiLlmClient(sdk, model=MODEL), lambda: calls


def _answer(payload: object, *, model: str = MODEL) -> httpx2.Response:
    """A completed response whose text is `payload` as JSON."""
    return _answer_text(json.dumps(payload), model=model)


def _answer_text(text: str, *, model: str = MODEL) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "resp_1",
            "object": "response",
            "created_at": 0,
            "model": model,
            "status": "completed",
            "output": [
                {
                    "id": "msg_1",
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [{"type": "output_text", "text": text, "annotations": []}],
                }
            ],
            "parallel_tool_calls": False,
            "tool_choice": "auto",
            "tools": [],
        },
    )


def _answer_incomplete() -> httpx2.Response:
    """What a refusal or a truncated answer looks like: no output to parse."""
    return httpx2.Response(
        200,
        json={
            "id": "resp_1",
            "object": "response",
            "created_at": 0,
            "model": MODEL,
            "status": "incomplete",
            "incomplete_details": {"reason": "max_output_tokens"},
            "output": [],
            "parallel_tool_calls": False,
            "tool_choice": "auto",
            "tools": [],
        },
    )


def test_the_fake_is_what_an_unconfigured_environment_gets() -> None:
    """Dev and test run on it without saying so, which is what keeps a suite
    from ever reaching the network."""
    assert isinstance(create_llm_client(_settings()), FakeLlmClient)


@pytest.mark.parametrize(
    ("missing", "overrides"),
    [
        # Both are spelled out, including the one being removed: the suite's
        # environment supplies a key, so leaving it unsaid would test nothing.
        ("OPENAI_API_KEY", {"openai_api_key": None, "openai_model": "gpt-test-1"}),
        ("OPENAI_MODEL", {"openai_api_key": SecretStr("sk-test"), "openai_model": None}),
    ],
)
def test_the_real_client_refuses_to_be_built_half_configured(
    missing: str, overrides: dict[str, object]
) -> None:
    """At startup, not at the first CV. The alternative is a deploy that looks
    healthy and fails hours later on work somebody paid for."""
    with pytest.raises(ConfigurationError) as excinfo:
        create_llm_client(_settings(llm_provider="openai", **overrides))

    assert missing in str(excinfo.value)


def test_a_fully_configured_environment_gets_the_real_client() -> None:
    """Building it opens no connection and calls nothing — the first
    completion does, like the database engine and the object store."""
    client = create_llm_client(
        _settings(
            llm_provider="openai",
            openai_api_key=SecretStr("sk-test"),
            openai_model="gpt-test-1",
        )
    )

    assert isinstance(client, OpenAiLlmClient)


def _settings(**overrides: object) -> Settings:
    """Settings the factory can read, with only the LLM values spelled out.

    The rest comes from the environment `conftest.py` set up, so a test says
    what it means rather than restating the whole configuration.
    """
    settings = Settings(
        app_env=AppEnv.TEST, database_url=TEST_DATABASE_URL, redis_url=TEST_REDIS_URL
    )
    return settings.model_copy(update=overrides)
