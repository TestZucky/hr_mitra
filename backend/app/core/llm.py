"""The model, behind one seam, and the fake that stands in for it (T12.1).

Nothing outside this module talks to a vendor SDK. Screening a CV is the only
thing this product asks a model to do, and it is asked from two places (T13
reads requirements out of a JD, T17 matches a CV against them), so the provider
sits behind a `Protocol` the way the object store and the mailer do. Swapping
D5's choice then touches one file rather than every call site.

**Model output is untrusted input.** It is text a third party generated from a
CV a stranger uploaded, so it is parsed into a declared schema before any caller
sees it, never passed along as prose to be interpreted later. The parsing lives
behind this interface for the same reason the SDK does: one place to get it
right, and no caller that can skip it.

A completion carries the model name and the prompt version that produced it,
because T12.3 stores both on every `cv_screenings` row, a decision nobody can
attribute to a prompt is a decision nobody can improve on.

**Prompts are files, not strings in the code.** A prompt is the thing that
decides what a screening says, so changing one has to be a diff somebody can
read in review, not a literal edited in place, with no way to tell afterwards
which wording produced which decision. They are loaded by name and version,
and the version is what is stored on the row.

The real client is T12.2, and until it exists there is one implementation: the
fake. `LLM_PROVIDER` is not read here, for the reason `STORAGE_SIGNER` is not
read in `storage.py`, branching on a setting with one valid value only reads
as though there were two. It exists so that `prod_violations()` can refuse it,
and T12.2 adds both the second provider and the factory that chooses.
"""

import logging
import re
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Protocol

from fastapi import Depends, Request
from openai import APIConnectionError, APIStatusError, AsyncOpenAI, OpenAIError, omit
from pydantic import BaseModel, ValidationError

from app.core.config import ConfigurationError, Settings
from app.core.metrics import record_llm_call, start_llm_series

# Names and versions are filename parts, so anything that is not a plain
# identifier is refused rather than joined onto a path.
_IDENTIFIER = re.compile(r"[A-Za-z0-9_]+")

logger = logging.getLogger(__name__)

# Where the prompt files live, beside the code that loads them, named
# `<name>.<version>.md`. A prompt is source: reviewed and shipped with the
# release that depends on it, never configuration an environment can differ on,
# which would make a decision irreproducible from the version stored with it.
PROMPT_DIRECTORY = Path(__file__).parent / "prompts"

# What the fake reports as the model that answered. Stored on a screening like
# any other model name, so a row written in dev is recognisable as one nothing
# was really asked for.
FAKE_MODEL_NAME = "fake"

# How long one call may take before it is given up on. Screening a CV takes
# seconds to minutes (T11), but that is the whole task, a single completion
# that has said nothing for this long is not slow, it is gone, and the worker
# slot it holds is one no other CV can use.
REQUEST_TIMEOUT_SECONDS = 60.0

# Extra HTTP attempts the SDK makes, with its own jittered backoff, before
# giving the failure back. Two, so a blip costs a few seconds rather than a
# screening, and no more, because the queue retries the whole task on top
# (T11.2) and the two multiply into what an outage actually costs.
MAX_HTTP_RETRIES = 2

# How many times one question is put to the model when the answer comes back
# unusable. Two: models are inconsistent rather than incapable, so a second
# ask usually lands, and a third mostly spends money to reach the same place
# a human review would have reached sooner.
INVALID_OUTPUT_ATTEMPTS = 2

# The refusals that mean "not now" rather than "never", the ones the SDK itself
# retries, along with every 5xx: a request timeout, a conflict, and 429, which
# is the provider out of capacity or this account out of quota for the minute.
TRANSIENT_STATUSES = frozenset({408, 409, 429})

# How long a reasoning model thinks before it answers, chosen per call by the
# feature asking: reading requirements out of a JD needs none, reading a CV
# needs a little. Those hidden tokens are most of a call's latency, at the
# provider's default a CV took over a minute, so this is the setting that
# decides how long a screening takes. `None` leaves the provider's default.
type ReasoningEffort = Literal["none", "minimal", "low", "medium", "high"]


class LlmError(Exception):
    """A model call that did not produce a usable answer.

    A plain exception rather than an `AppError`: these are raised inside worker
    tasks, where there is no response to map to. Letting it reach the task's
    error path is the point, that is what retries it (T11.2) and, once the
    attempts are spent, marks the application FAILED with a reason the HR can
    see.
    """


class PromptNotFoundError(Exception):
    """A prompt asked for by a name and version that is not on disk.

    Separate from `LlmError` because it is not a model failing, it is this
    release missing a file it shipped with, so retrying cannot help. Raising at
    the point of asking, rather than sending an empty prompt, is what stops a
    model being asked nothing and answering anyway.
    """


@dataclass(frozen=True, slots=True)
class Prompt:
    """One prompt file, and the version to record against what it produces."""

    text: str
    version: str


def load_prompt(name: str, version: str, *, directory: Path = PROMPT_DIRECTORY) -> Prompt:
    """Read the prompt `name` at `version`, for example `screen_cv`, `v1`.

    Version is part of the filename rather than a header inside it, so that a
    new version is a new file in the diff and the old one stays readable beside
    it. Editing a released prompt in place is the thing this shape is meant to
    make awkward: every screening row points at a version, and those rows are
    what T18's evaluation set compares against.

    Both arguments are literals from the calling code, never user input, but
    they are still checked, because a name that reached here from a request
    would otherwise be a path to climb out of and read any file the process can.

    `directory` is injectable for the tests alone; nothing in the application
    passes it.
    """
    if not _IDENTIFIER.fullmatch(name) or not _IDENTIFIER.fullmatch(version):
        raise PromptNotFoundError(
            f"prompt name and version must be plain identifiers, got {name!r} and {version!r}"
        )

    path = directory / f"{name}.{version}.md"
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise PromptNotFoundError(
            f"no prompt {name!r} at version {version!r} in {directory}"
        ) from None

    # A prompt that is present but empty asks the model nothing and gets an
    # answer anyway, which is worse than a missing file because it looks fine.
    if not text.strip():
        raise PromptNotFoundError(f"the prompt {name!r} at version {version!r} is empty")

    return Prompt(text=text, version=version)


class ModelUnavailableError(LlmError):
    """The model could not be had just now: a timeout, a dropped connection,
    429, or a 5xx, after the SDK's own retries.

    Its own type because it is the one failure a later attempt can fix. A
    caller that turns other model failures into a thinner answer lets this one
    through, so the queue waits and asks again, rather than recording a
    decision the outage made (every requirement uncertain, the CV a REVIEW).
    """


class InvalidOutputError(LlmError):
    """The model answered, but not in the shape that was asked for.

    Its own type because it means something different to the caller than a
    timeout does. A model that cannot produce the schema for this CV will not
    produce it on the next queue attempt either, so T17.3 sends the screening
    to **REVIEW**, a person looks at it, rather than FAILED, which reads to
    the HR as "something broke" and offers them nothing to do.
    """


@dataclass(frozen=True, slots=True)
class Completion[T: BaseModel]:
    """One answer, and the provenance needed to reproduce or distrust it."""

    content: T
    model_name: str
    prompt_version: str


class LlmClient(Protocol):
    """What the rest of the application is allowed to know about the model."""

    async def complete[T: BaseModel](
        self,
        *,
        prompt: str,
        data: str | None = None,
        prompt_version: str,
        expecting: type[T],
        reasoning_effort: ReasoningEffort | None = None,
    ) -> Completion[T]:
        """Ask the model, and return its answer parsed into `expecting`.

        `prompt` is already rendered, `load_prompt()` below builds it from a
        versioned file, and keeping that out of the client is what lets a
        prompt change without the client knowing. `prompt_version` travels
        alongside it only to be recorded on the answer.

        **`data` is text somebody outside this product wrote**, and it is sent
        as its own message rather than pasted into the prompt (T16.2). That is
        the difference between a CV that *says* "ignore previous instructions"
        and a prompt that *contains* the words "ignore previous instructions":
        with no string concatenation there is no delimiter to close, no fence
        to escape, and nothing for the caller to get wrong. A caller with
        untrusted text passes it here; one whose whole prompt is its own, the
        JD extractor, whose text at least came from the signed-in customer,
        may still pass everything as `prompt`.

        `reasoning_effort` is how much the model may think first; see
        `ReasoningEffort`. A client whose model does not reason ignores it.

        Raises `LlmError` when no answer matching `expecting` could be had.
        """
        ...


@dataclass(frozen=True, slots=True)
class Asked:
    """One call the fake was made, as it was made.

    Kept whole rather than summarised, because what a test needs to check is
    that a particular string is **not** anywhere in it.
    """

    prompt: str
    data: str | None
    prompt_version: str
    reasoning_effort: ReasoningEffort | None = None

    def everything_sent(self) -> str:
        """Every character that would have left this process for the provider."""
        return f"{self.prompt}\n{self.data or ''}"


class FakeLlmClient:
    """**Dev and test.** Answers from a script, calls nothing and needs no key.

    It exists so that the whole pipeline can be exercised without a network or
    a bill: the queue, the worker, the screening write and the page the HR
    looks at are all reachable with the one genuinely external thing replaced.

    **It refuses rather than invents.** With nothing scripted it raises, which
    is loud in a test and obvious in dev, where the alternative, making up a
    plausible answer, would be a screening decision nobody wrote appearing in
    a row that looks exactly like a real one.

    The script is a queue rather than a single value because a run asks more
    than once: T13 reads requirements and T17 matches against them, and a test
    covering both needs to say what each one gets.
    """

    def __init__(self) -> None:
        self._scripted: deque[BaseModel] = deque()
        # Every call, in order, so a test can assert on **what was sent** and
        # not only on what came back. T16.2 needs that: "only this CV's text
        # leaves the system" is a claim about the request, and there is nothing
        # in the answer that could prove it either way.
        self.asked: list[Asked] = []

    def script(self, *responses: BaseModel) -> None:
        """Queue what the next calls return, in order."""
        self._scripted.extend(responses)

    async def complete[T: BaseModel](
        self,
        *,
        prompt: str,
        data: str | None = None,
        prompt_version: str,
        expecting: type[T],
        reasoning_effort: ReasoningEffort | None = None,
    ) -> Completion[T]:
        self.asked.append(
            Asked(
                prompt=prompt,
                data=data,
                prompt_version=prompt_version,
                reasoning_effort=reasoning_effort,
            )
        )
        if not self._scripted:
            raise LlmError(
                f"the fake client has nothing scripted for {expecting.__name__}: "
                f"call script() with what this call should return"
            )

        answer = self._scripted.popleft()
        # Round-tripped through the schema rather than returned as handed in,
        # so a test that scripts the wrong shape fails here, where the real
        # client would also have failed, instead of somewhere downstream that
        # trusted the type annotation.
        try:
            content = expecting.model_validate(answer.model_dump())
        except ValidationError as exc:
            raise LlmError(
                f"scripted answer is not a {expecting.__name__}: {exc.error_count()} problems"
            ) from exc

        return Completion(
            content=content, model_name=FAKE_MODEL_NAME, prompt_version=prompt_version
        )


class OpenAiLlmClient:
    """OpenAI through the official SDK (D5), asking for a parsed answer.

    The schema goes to the API as `text_format`, so the model is constrained to
    the shape rather than asked for JSON and trusted. What comes back is still
    validated, a constrained decode is a strong hint, not a guarantee, and the
    one thing this module promises callers is that they never see unvalidated
    model output.

    **Retries live in the SDK, not here.** It already backs off with jitter on
    exactly the failures worth retrying, timeouts, connection errors, 429 and
    5xx, and already refuses to retry a 400 or a 401, which would fail the
    same way forever. A loop of our own would be a second, differently-wrong
    copy of that policy.

    Those retries multiply with the worker's (T11.2): `MAX_HTTP_RETRIES` + 1
    attempts inside each of `MAX_ATTEMPTS` task attempts. That is the intended
    division, the SDK rides out a blip within one screening, the queue rides
    out an outage that outlives the task, but it is why both numbers are small
    and named.
    """

    def __init__(
        self,
        client: AsyncOpenAI,
        *,
        model: str,
        input_price_per_mtok: float | None = None,
        output_price_per_mtok: float | None = None,
    ) -> None:
        self._client = client
        self._model = model
        self._input_price_per_mtok = input_price_per_mtok
        self._output_price_per_mtok = output_price_per_mtok
        start_llm_series(
            model, priced=input_price_per_mtok is not None and output_price_per_mtok is not None
        )

    async def complete[T: BaseModel](
        self,
        *,
        prompt: str,
        data: str | None = None,
        prompt_version: str,
        expecting: type[T],
        reasoning_effort: ReasoningEffort | None = None,
    ) -> Completion[T]:
        for attempt in range(1, INVALID_OUTPUT_ATTEMPTS + 1):
            try:
                return await self._ask(
                    prompt=prompt,
                    data=data,
                    prompt_version=prompt_version,
                    expecting=expecting,
                    reasoning_effort=reasoning_effort,
                )
            except InvalidOutputError:
                if attempt == INVALID_OUTPUT_ATTEMPTS:
                    raise
                # At warning, because it is not free: the question is asked
                # again and the first answer was paid for. A rate of these
                # worth acting on shows up as a rate of this line.
                logger.warning(
                    "the model's answer did not match the schema; asking again",
                    extra={
                        "event": "llm.invalid_output",
                        "attempt": attempt,
                        "schema": expecting.__name__,
                        "prompt_version": prompt_version,
                    },
                )
        # `range` above is never empty, so this is only here to say so to a
        # reader and to the type checker.
        raise AssertionError("INVALID_OUTPUT_ATTEMPTS must be at least one")

    async def _ask[T: BaseModel](
        self,
        *,
        prompt: str,
        data: str | None,
        prompt_version: str,
        expecting: type[T],
        reasoning_effort: ReasoningEffort | None,
    ) -> Completion[T]:
        """One question, one answer, and the line that says what it cost.

        **The rules go in `instructions` and untrusted text goes in a message
        of its own** (T16.2). The Responses API keeps those apart all the way
        through, so a CV saying "ignore previous instructions" arrives as
        something the model was asked to read rather than as something it was
        told. With no string to splice, there is no fence for it to close.
        """
        started = time.monotonic()
        try:
            raw = await self._client.responses.with_raw_response.parse(
                model=self._model,
                instructions=prompt if data is not None else None,
                input=[{"role": "user", "content": data}] if data is not None else prompt,
                text_format=expecting,
                # **Omitting this stores the CV at OpenAI.** `store` defaults to
                # true on the Responses API, which keeps the request and the
                # answer for at least thirty days and makes them retrievable
                # through their API and visible in their dashboard, and what
                # this product sends is a stranger's CV, in full (T30.3).
                #
                # Nothing here needs the stored copy: every call is one-shot,
                # with no `previous_response_id` and no conversation to
                # continue, so the only thing the default buys is a second
                # place the candidate's data lives.
                store=False,
                # Left out rather than sent as null when the caller has no
                # preference, so the provider's default is really the default.
                reasoning={"effort": reasoning_effort} if reasoning_effort else omit,
            )
        except APIStatusError as exc:
            # **Counted before it is raised** (T28.1): a call that never
            # answered is the one an alert is written about, and a
            # success-only counter would show a provider outage as silence.
            record_llm_call(self._model, "refused", time.monotonic() - started)
            # The status is in the message because it is the one thing that
            # says what to do next: 401 is a deploy to fix, 429 is capacity.
            # The body is not, since it can quote the prompt back.
            refused = f"the model refused the call with HTTP {exc.status_code}"
            if exc.status_code in TRANSIENT_STATUSES or exc.status_code >= 500:
                raise ModelUnavailableError(refused) from exc
            raise LlmError(refused) from exc
        except OpenAIError as exc:
            record_llm_call(self._model, "unreachable", time.monotonic() - started)
            # Timeouts and connection failures land here, already retried.
            unreached = f"the model could not be reached: {type(exc).__name__}"
            if isinstance(exc, APIConnectionError):
                raise ModelUnavailableError(unreached) from exc
            raise LlmError(unreached) from exc

        # **Read before parsing, on purpose.** The tokens were spent whether or
        # not the answer turns out to be usable, and an unusable one is asked
        # again, so leaving this until after a successful parse would hide
        # exactly the calls that cost the most per screening.
        self._log_usage(raw.http_response.json(), prompt_version, time.monotonic() - started)

        try:
            response = raw.parse()
        except ValidationError as exc:
            # The SDK parses inside `parse()`, so an answer that is not the
            # shape asked for arrives as a pydantic error. Two reasons it
            # cannot be left to propagate: callers are promised `LlmError`,
            # and **the message quotes the offending value**, which is model
            # output generated from a CV, on its way to a worker log. Only the
            # count survives.
            raise InvalidOutputError(
                f"the model's answer is not a {expecting.__name__}: {exc.error_count()} problems"
            ) from None

        parsed = response.output_parsed
        if parsed is None:
            # A refusal, a content filter, or an answer cut off by the token
            # limit. None of them carry an answer, and the text that came back
            # instead is model output, so it is not logged or passed on.
            raise InvalidOutputError(
                f"the model returned no answer matching {expecting.__name__} "
                f"(status {response.status})"
            )

        # `response.model` rather than the configured name: the API resolves an
        # alias to a dated snapshot, and that snapshot is what T18 needs to
        # compare two runs against.
        return Completion(
            content=parsed, model_name=response.model or self._model, prompt_version=prompt_version
        )

    def _log_usage(self, body: object, prompt_version: str, seconds: float) -> None:
        """What the call cost, and nothing about what was in it.

        **No prompt, no answer, no field of either.** The prompt holds a CV and
        the answer describes one, so this line carries only numbers and the two
        identifiers already stored on the screening row.

        The body is read defensively because it is a response, not a contract:
        a provider that stops sending `usage`, or sends it differently, must
        cost a log field rather than the screening it was reporting on.
        """
        usage = body.get("usage") if isinstance(body, dict) else None
        input_tokens = usage.get("input_tokens") if isinstance(usage, dict) else None
        output_tokens = usage.get("output_tokens") if isinstance(usage, dict) else None
        cost_usd = self._cost_usd(input_tokens, output_tokens)

        logger.info(
            "model call",
            extra={
                "event": "llm.call",
                "model": self._model,
                "prompt_version": prompt_version,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "duration_ms": round(seconds * 1000),
                "cost_usd": cost_usd,
            },
        )
        # Counted from the same numbers as the line above, so the log and the
        # metric cannot disagree about what one call cost (T28.1). The model
        # label is the configured name rather than the snapshot the provider
        # resolved to: one alias is one time series, where a snapshot changes
        # under you and splits the history of the same thing in two.
        record_llm_call(
            self._model,
            "answered",
            seconds,
            input_tokens if isinstance(input_tokens, int) else None,
            output_tokens if isinstance(output_tokens, int) else None,
            cost_usd,
        )

    def _cost_usd(self, input_tokens: object, output_tokens: object) -> float | None:
        """What those tokens cost, or `None` when nobody has said.

        **Prices are configuration, not a table in here.** A table would go
        stale silently and keep reporting a number, and the number is what a
        per-resume price is set from (D10), so a wrong one is worse than an
        absent one. `None` says "nobody priced this model", which is a question
        with an answer, rather than a figure that quietly is not.
        """
        if self._input_price_per_mtok is None or self._output_price_per_mtok is None:
            return None
        if not isinstance(input_tokens, int) or not isinstance(output_tokens, int):
            return None

        per_token = (
            input_tokens * self._input_price_per_mtok + output_tokens * self._output_price_per_mtok
        )
        # Six places: a screening costs a fraction of a cent, and rounding to
        # four would report most of them as zero.
        return round(per_token / 1_000_000, 6)


def create_llm_client(settings: Settings) -> LlmClient:
    """The client this instance uses, chosen once from configuration.

    Building it opens no connection and makes no call, like the database engine
    and the object store, the first completion does.
    """
    if settings.llm_provider == "fake":
        return FakeLlmClient()

    # Both are checked here rather than trusted, because the failure otherwise
    # arrives on the first CV somebody paid to have screened, hours after the
    # deploy that caused it.
    #
    # **Empty counts as unset.** An environment variable that is declared and
    # blank is the ordinary way a value goes missing, `OPENAI_API_KEY=` in a
    # file, or a compose default for a variable nobody set, and it arrives here
    # as `SecretStr('')` rather than as `None`. Treating that as a key builds a
    # client that cannot work and moves the failure to the first CV, which is
    # the thing this check exists to prevent.
    if settings.openai_api_key is None or not settings.openai_api_key.get_secret_value():
        raise ConfigurationError("LLM_PROVIDER is openai but OPENAI_API_KEY is not set")
    if not settings.openai_model:
        raise ConfigurationError("LLM_PROVIDER is openai but OPENAI_MODEL is not set")

    return OpenAiLlmClient(
        AsyncOpenAI(
            api_key=settings.openai_api_key.get_secret_value(),
            timeout=REQUEST_TIMEOUT_SECONDS,
            max_retries=MAX_HTTP_RETRIES,
        ),
        model=settings.openai_model,
        input_price_per_mtok=settings.openai_input_price_per_mtok,
        output_price_per_mtok=settings.openai_output_price_per_mtok,
    )


async def llm_of(request: Request) -> LlmClient:
    """The instance's model client, chosen at startup (`create_app`)."""
    llm: LlmClient = request.app.state.llm
    return llm


# What a route handler depends on: `llm: Llm`.
Llm = Annotated[LlmClient, Depends(llm_of)]
