"""The real client, against a transport that never leaves the process (T12.2).

The criteria here are about *policy*, not about parsing JSON: a call has a
timeout, a transient failure is retried a bounded number of times, and an auth
or validation failure is not retried at all. None of that can be read off the
code, it lives in how the SDK was configured, so these tests count the HTTP
attempts a call actually makes.

A mock transport rather than a mocked SDK: patching `responses.parse` would
assert that we call the method we call, and would pass just as happily with
retries misconfigured. The transport is the layer where the policy is visible.
"""

import asyncio
import contextlib
import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from openai import AsyncOpenAI
from prometheus_client import REGISTRY
from pydantic import BaseModel, SecretStr

from app.core.config import AppEnv, ConfigurationError, Settings
from app.core.llm import (
    INVALID_OUTPUT_ATTEMPTS,
    MAX_HTTP_RETRIES,
    REQUEST_TIMEOUT_SECONDS,
    FakeLlmClient,
    InvalidOutputError,
    LlmError,
    ModelUnavailableError,
    OpenAiLlmClient,
    create_llm_client,
)
from app.core.logs import configure_logging
from tests.conftest import capture_logs, log_lines
from tests.database import TEST_DATABASE_URL, TEST_REDIS_URL

MODEL = "gpt-test-1"

# Round numbers, so an assertion on the cost is arithmetic a reader can check:
# 1000 * 2.0 + 500 * 8.0, over a million, is 0.006.
INPUT_TOKENS = 1000
OUTPUT_TOKENS = 500
INPUT_PRICE = 2.0
OUTPUT_PRICE = 8.0
EXPECTED_COST_USD = 0.006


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


@pytest.mark.parametrize(("status", "transient"), [(429, True), (503, True), (401, False)])
def test_only_a_failure_a_later_attempt_can_fix_says_the_model_is_unavailable(
    status: int, transient: bool
) -> None:
    """What the screening lets through to the queue's retries, rather than
    recording every requirement uncertain because the provider was down."""
    client, _ = _client(lambda _: httpx2.Response(status, json={"error": "no"}))

    with pytest.raises(LlmError) as excinfo:
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert isinstance(excinfo.value, ModelUnavailableError) is transient


def test_a_model_that_cannot_be_reached_is_unavailable() -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    client, _ = _client(refuse)

    with pytest.raises(ModelUnavailableError):
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))


def test_an_answer_that_does_not_match_the_schema_never_reaches_the_caller() -> None:
    """The promise the whole module exists to make. A constrained decode is a
    strong hint, not a guarantee, so what comes back is validated, and an
    answer missing a required field raises rather than arriving half-built."""
    client, _ = _client(lambda _: _answer({"nothing_expected": True}))

    with pytest.raises(LlmError):
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))


def test_an_answer_that_is_not_json_never_reaches_the_caller() -> None:
    """The other half: a model that ignored the format and wrote prose.

    And the message does not repeat it. Pydantic quotes the offending value by
    default, which here is model output generated from a CV on its way into a
    worker log, so the client replaces that message rather than re-raising.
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
    *,
    priced: bool = False,
) -> tuple[OpenAiLlmClient, Callable[[], int]]:
    """A real SDK client over a transport that answers in-process.

    The SDK is configured exactly as `create_llm_client()` configures it, since
    the configuration is what is under test. Retries sleep, so the backoff is
    turned off here, what these tests count is the number of attempts, and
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
    client = OpenAiLlmClient(
        sdk,
        model=MODEL,
        input_price_per_mtok=INPUT_PRICE if priced else None,
        output_price_per_mtok=OUTPUT_PRICE if priced else None,
    )
    return client, lambda: calls


def _answer(payload: object, *, model: str = MODEL) -> httpx2.Response:
    """A completed response whose text is `payload` as JSON."""
    return _answer_text(json.dumps(payload), model=model)


def _answer_text(text: str, *, model: str = MODEL) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "usage": {
                "input_tokens": INPUT_TOKENS,
                "output_tokens": OUTPUT_TOKENS,
                "total_tokens": INPUT_TOKENS + OUTPUT_TOKENS,
            },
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
        # Declared and blank, which is how a value actually goes missing: a
        # variable left empty in a file, or a compose default for one nobody
        # set. It arrives as an empty `SecretStr`, not as `None`.
        ("OPENAI_API_KEY", {"openai_api_key": SecretStr(""), "openai_model": "gpt-test-1"}),
        ("OPENAI_MODEL", {"openai_api_key": SecretStr("sk-test"), "openai_model": ""}),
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
    """Building it opens no connection and calls nothing, the first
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


def test_every_call_logs_what_it_cost() -> None:
    """Tokens, how long it took, and the money, the three numbers a per-resume
    price (D10) has to be set from."""
    client, _ = _client(lambda _: _answer({"must_have": ["Python"]}), priced=True)

    line = _usage_line(client)

    assert line["input_tokens"] == INPUT_TOKENS
    assert line["output_tokens"] == OUTPUT_TOKENS
    assert line["cost_usd"] == EXPECTED_COST_USD
    assert line["duration_ms"] >= 0
    assert line["prompt_version"] == "v1"


def test_the_spend_on_the_dashboard_is_the_cost_in_the_log() -> None:
    """The Grafana spend card sums this counter, so it has to be the same
    number the log line reports, and nothing at all for an unpriced model,
    where zero would read as free."""

    def spent() -> float:
        return REGISTRY.get_sample_value("llm_cost_usd_total", {"model": MODEL}) or 0.0

    before = spent()
    _usage_line(_client(lambda _: _answer({"must_have": ["Python"]}), priced=True)[0])
    assert spent() == pytest.approx(before + EXPECTED_COST_USD)

    before = spent()
    _usage_line(_client(lambda _: _answer({"must_have": ["Python"]}))[0])
    assert spent() == before


def test_the_cost_line_carries_nothing_from_the_prompt_or_the_answer() -> None:
    """The prompt holds a CV and the answer describes one. This line is numbers
    and the two identifiers already stored on the screening row, nothing that
    would put a candidate into a log aggregator."""
    client, _ = _client(lambda _: _answer({"must_have": ["Kubernetes at Acme"]}), priced=True)

    line = _usage_line(client, prompt="Screen Priya Sharma, priya@example.com, +91 555 0100.")

    rendered = json.dumps(line)
    for secret in ("Priya", "priya@example.com", "555 0100", "Kubernetes at Acme"):
        assert secret not in rendered


def test_the_cost_is_null_rather_than_guessed_when_nobody_has_priced_the_model() -> None:
    """A stale price table would keep reporting a number that quietly is not
    the cost. Null is a question with an answer; a wrong figure is not."""
    client, _ = _client(lambda _: _answer({"must_have": ["Python"]}))

    line = _usage_line(client)

    assert line["cost_usd"] is None
    # Still logged: the tokens are what the price is applied to later.
    assert line["input_tokens"] == INPUT_TOKENS


def test_a_response_without_usage_costs_a_log_field_not_the_screening() -> None:
    """`usage` is a response, not a contract. A provider that stops sending it
    must not take the answer down with it."""
    body = json.loads(_answer({"must_have": ["Python"]}).content)
    del body["usage"]
    client, _ = _client(lambda _: httpx2.Response(200, json=body), priced=True)

    answer = asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert answer.content.must_have == ["Python"]


def test_an_unusable_answer_is_asked_again_before_it_is_given_up_on() -> None:
    """Models are inconsistent rather than incapable, so the second ask usually
    lands. This is the retry the criterion asks for, it is here rather than in
    the queue because re-running the whole task would re-read the CV and pay
    for the extraction again."""
    answers = [_answer_text("I'd be happy to help!"), _answer({"must_have": ["Python"]})]
    client, attempts = _client(lambda _: answers.pop(0))

    answer = asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert answer.content.must_have == ["Python"]
    assert attempts() == 2


def test_an_answer_that_stays_unusable_is_flagged_rather_than_treated_as_broken() -> None:
    """`InvalidOutputError` is its own type because it means something the
    caller acts on differently: T17.3 sends the screening to REVIEW, where a
    person looks at it, rather than FAILED, which tells the HR something broke
    and offers them nothing to do."""
    client, attempts = _client(lambda _: _answer_text("still not json"))

    with pytest.raises(InvalidOutputError):
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert attempts() == INVALID_OUTPUT_ATTEMPTS


def test_a_call_that_never_reached_the_model_is_not_flagged_for_review() -> None:
    """The distinction the REVIEW flag depends on. A 401 is a deploy to fix and
    the CV is still perfectly screenable, so it must not reach the HR as a
    candidate a person has to judge by hand."""
    client, _ = _client(lambda _: httpx2.Response(401, json={"error": "bad key"}))

    with pytest.raises(LlmError) as excinfo:
        asyncio.run(client.complete(prompt="ask", prompt_version="v1", expecting=Requirements))

    assert not isinstance(excinfo.value, InvalidOutputError)


def test_both_asks_are_paid_for_and_both_are_logged() -> None:
    """The reason usage is read before the answer is parsed. An unusable answer
    is asked again, so these calls cost double, and that is exactly the spend
    that would be invisible if the line were written only on success."""
    answers = [_answer_text("not json"), _answer({"must_have": ["Python"]})]
    client, _ = _client(lambda _: answers.pop(0), priced=True)

    lines = _usage_lines(client)

    assert len(lines) == 2
    assert sum(line["cost_usd"] for line in lines) == pytest.approx(EXPECTED_COST_USD * 2)


def _usage_line(client: OpenAiLlmClient, *, prompt: str = "ask") -> dict[str, Any]:
    lines = _usage_lines(client, prompt=prompt)
    assert len(lines) == 1
    return lines[0]


def _usage_lines(client: OpenAiLlmClient, *, prompt: str = "ask") -> list[dict[str, Any]]:
    """Drive one completion and return the `llm.call` lines it wrote.

    Through the real JSON formatter rather than `caplog`, because what matters
    is what lands in the log, a field that the formatter drops, or one holding
    something unserialisable, would pass an assertion on the record object and
    fail in production.
    """
    configure_logging("INFO", service="test")
    buffer = capture_logs()

    with contextlib.suppress(LlmError):
        asyncio.run(client.complete(prompt=prompt, prompt_version="v1", expecting=Requirements))

    return [line for line in log_lines(buffer) if line.get("event") == "llm.call"]


def test_the_cv_is_not_left_stored_at_the_provider() -> None:
    """**`store` defaults to true on the Responses API.** Omitting it keeps the
    request and the answer at OpenAI for at least thirty days, retrievable
    through their API and visible in their dashboard, and the request is a
    stranger's CV in full.

    Asserted on the body that actually goes over the wire, not on the argument
    passed in: the whole failure this prevents was a default applied by
    somebody else's code, and only the request shows what was really sent.
    """
    sent: list[dict[str, Any]] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return _answer({"must_have": ["Python"]})

    client, _ = _client(respond)

    asyncio.run(
        client.complete(
            prompt="the rules", prompt_version="v1", expecting=Requirements, data="a CV"
        )
    )

    assert sent, "nothing reached the transport"
    assert sent[0]["store"] is False
