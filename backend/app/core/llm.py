"""The model, behind one seam — and the fake that stands in for it (T12.1).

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
because T12.3 stores both on every `cv_screenings` row — a decision nobody can
attribute to a prompt is a decision nobody can improve on.

**Prompts are files, not strings in the code.** A prompt is the thing that
decides what a screening says, so changing one has to be a diff somebody can
read in review — not a literal edited in place, with no way to tell afterwards
which wording produced which decision. They are loaded by name and version,
and the version is what is stored on the row.

The real client is T12.2, and until it exists there is one implementation: the
fake. `LLM_PROVIDER` is not read here, for the reason `STORAGE_SIGNER` is not
read in `storage.py` — branching on a setting with one valid value only reads
as though there were two. It exists so that `prod_violations()` can refuse it,
and T12.2 adds both the second provider and the factory that chooses.
"""

import re
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ValidationError

# Names and versions are filename parts, so anything that is not a plain
# identifier is refused rather than joined onto a path.
_IDENTIFIER = re.compile(r"[A-Za-z0-9_]+")

# Where the prompt files live, beside the code that loads them, named
# `<name>.<version>.md`. A prompt is source: reviewed and shipped with the
# release that depends on it, never configuration an environment can differ on
# — which would make a decision irreproducible from the version stored with it.
PROMPT_DIRECTORY = Path(__file__).parent / "prompts"

# What the fake reports as the model that answered. Stored on a screening like
# any other model name, so a row written in dev is recognisable as one nothing
# was really asked for.
FAKE_MODEL_NAME = "fake"


class LlmError(Exception):
    """A model call that did not produce a usable answer.

    A plain exception rather than an `AppError`: these are raised inside worker
    tasks, where there is no response to map to. Letting it reach the task's
    error path is the point — that is what retries it (T11.2) and, once the
    attempts are spent, marks the application FAILED with a reason the HR can
    see.
    """


class PromptNotFoundError(Exception):
    """A prompt asked for by a name and version that is not on disk.

    Separate from `LlmError` because it is not a model failing — it is this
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
    """Read the prompt `name` at `version` — for example `screen_cv`, `v1`.

    Version is part of the filename rather than a header inside it, so that a
    new version is a new file in the diff and the old one stays readable beside
    it. Editing a released prompt in place is the thing this shape is meant to
    make awkward: every screening row points at a version, and those rows are
    what T18's evaluation set compares against.

    Both arguments are literals from the calling code, never user input — but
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


@dataclass(frozen=True, slots=True)
class Completion[T: BaseModel]:
    """One answer, and the provenance needed to reproduce or distrust it."""

    content: T
    model_name: str
    prompt_version: str


class LlmClient(Protocol):
    """What the rest of the application is allowed to know about the model."""

    async def complete[T: BaseModel](
        self, *, prompt: str, prompt_version: str, expecting: type[T]
    ) -> Completion[T]:
        """Ask the model, and return its answer parsed into `expecting`.

        `prompt` is already rendered — `load_prompt()` below builds it from a
        versioned file, and keeping that out of the client is what lets a
        prompt change without the client knowing. `prompt_version` travels
        alongside it only to be recorded on the answer.

        Raises `LlmError` when no answer matching `expecting` could be had.
        """
        ...


class FakeLlmClient:
    """**Dev and test.** Answers from a script, calls nothing and needs no key.

    It exists so that the whole pipeline can be exercised without a network or
    a bill: the queue, the worker, the screening write and the page the HR
    looks at are all reachable with the one genuinely external thing replaced.

    **It refuses rather than invents.** With nothing scripted it raises, which
    is loud in a test and obvious in dev, where the alternative — making up a
    plausible answer — would be a screening decision nobody wrote appearing in
    a row that looks exactly like a real one.

    The script is a queue rather than a single value because a run asks more
    than once: T13 reads requirements and T17 matches against them, and a test
    covering both needs to say what each one gets.
    """

    def __init__(self) -> None:
        self._scripted: deque[BaseModel] = deque()

    def script(self, *responses: BaseModel) -> None:
        """Queue what the next calls return, in order."""
        self._scripted.extend(responses)

    async def complete[T: BaseModel](
        self, *, prompt: str, prompt_version: str, expecting: type[T]
    ) -> Completion[T]:
        if not self._scripted:
            raise LlmError(
                f"the fake client has nothing scripted for {expecting.__name__} — "
                f"call script() with what this call should return"
            )

        answer = self._scripted.popleft()
        # Round-tripped through the schema rather than returned as handed in,
        # so a test that scripts the wrong shape fails here — where the real
        # client would also have failed — instead of somewhere downstream that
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
