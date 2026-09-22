"""The model seam, and the fake everything else runs against (T12.1).

What is worth pinning about the fake is not that a dict comes back — it is that
it behaves like a client rather than like a helpful test double. It refuses when
it has nothing to say, and it rejects an answer of the wrong shape, because both
are things the real client will do and a fake that is softer than what it stands
in for moves the failure to production.

The prompt loader is pinned on the rules that make a decision traceable: a
version is a separate file, a missing or empty one fails loudly, and a name is
never a path.
"""

import asyncio
from pathlib import Path

import pytest
from pydantic import BaseModel

from app.core.llm import (
    FAKE_MODEL_NAME,
    PROMPT_DIRECTORY,
    Completion,
    FakeLlmClient,
    LlmError,
    PromptNotFoundError,
    load_prompt,
)


class Requirements(BaseModel):
    """A stand-in for what T13 will ask a model for."""

    must_have: list[str]
    nice_to_have: list[str] = []


class Decision(BaseModel):
    """A different shape, for the tests that care that the schema is enforced."""

    verdict: str


def test_a_scripted_answer_comes_back_parsed_and_attributed() -> None:
    """The happy path, and the two fields T12.3 stores on every screening."""

    async def check() -> None:
        client = FakeLlmClient()
        client.script(Requirements(must_have=["Python", "PostgreSQL"]))

        answer = await client.complete(
            prompt="List the requirements.", prompt_version="v1", expecting=Requirements
        )

        assert isinstance(answer, Completion)
        assert answer.content.must_have == ["Python", "PostgreSQL"]
        assert answer.model_name == FAKE_MODEL_NAME
        # Carried through untouched: it is what a screening row is attributed
        # to, so a client that invented its own would make the column a lie.
        assert answer.prompt_version == "v1"

    asyncio.run(check())


def test_the_fake_refuses_rather_than_invents_an_answer() -> None:
    """A fake that made something up would put a screening decision nobody
    wrote into a row indistinguishable from a real one. The error names the
    schema, because the question a developer has at that moment is which call
    went unscripted."""

    async def check() -> None:
        client = FakeLlmClient()

        with pytest.raises(LlmError) as excinfo:
            await client.complete(prompt="ask", prompt_version="v1", expecting=Requirements)

        assert "Requirements" in str(excinfo.value)

    asyncio.run(check())


def test_an_answer_of_the_wrong_shape_is_rejected() -> None:
    """The reason the fake re-validates what it was handed instead of trusting
    the annotation: the real client parses untrusted model output, so a test
    scripting the wrong shape has to fail in the same place rather than pass
    here and break against the provider."""

    async def check() -> None:
        client = FakeLlmClient()
        client.script(Decision(verdict="PASS"))

        with pytest.raises(LlmError) as excinfo:
            await client.complete(prompt="ask", prompt_version="v1", expecting=Requirements)

        assert "Requirements" in str(excinfo.value)

    asyncio.run(check())


def test_answers_are_handed_out_in_the_order_they_were_scripted() -> None:
    """One run asks more than once — T13 for requirements, then T17 for a match
    against them — so a test has to be able to say what each call gets."""

    async def check() -> None:
        client = FakeLlmClient()
        client.script(Requirements(must_have=["first"]), Requirements(must_have=["second"]))

        first = await client.complete(prompt="a", prompt_version="v1", expecting=Requirements)
        second = await client.complete(prompt="b", prompt_version="v1", expecting=Requirements)

        assert first.content.must_have == ["first"]
        assert second.content.must_have == ["second"]

    asyncio.run(check())


def test_a_prompt_is_read_by_name_and_version(tmp_path: Path) -> None:
    """The happy path, and the version coming back so it can be stored against
    whatever the prompt produced."""
    (tmp_path / "screen_cv.v2.md").write_text("Match this CV.", encoding="utf-8")

    prompt = load_prompt("screen_cv", "v2", directory=tmp_path)

    assert prompt.text == "Match this CV."
    assert prompt.version == "v2"


def test_versions_are_separate_files_rather_than_one_edited_in_place(tmp_path: Path) -> None:
    """The whole reason the version is in the filename: T18 compares runs
    against the prompt that produced them, so v1 has to stay readable after v2
    ships."""
    (tmp_path / "screen_cv.v1.md").write_text("First wording.", encoding="utf-8")
    (tmp_path / "screen_cv.v2.md").write_text("Second wording.", encoding="utf-8")

    assert load_prompt("screen_cv", "v1", directory=tmp_path).text == "First wording."
    assert load_prompt("screen_cv", "v2", directory=tmp_path).text == "Second wording."


def test_a_missing_prompt_fails_by_name(tmp_path: Path) -> None:
    """Loudly, and saying which one: this is a file the release forgot to ship,
    so no retry helps and the message is the whole diagnosis."""
    with pytest.raises(PromptNotFoundError) as excinfo:
        load_prompt("screen_cv", "v1", directory=tmp_path)

    assert "screen_cv" in str(excinfo.value)
    assert "v1" in str(excinfo.value)


def test_an_empty_prompt_is_refused(tmp_path: Path) -> None:
    """Worse than a missing one, because it looks fine: the model would be
    asked nothing and would answer anyway."""
    (tmp_path / "screen_cv.v1.md").write_text("   \n", encoding="utf-8")

    with pytest.raises(PromptNotFoundError):
        load_prompt("screen_cv", "v1", directory=tmp_path)


@pytest.mark.parametrize("name", ["../config", "screen/cv", "screen_cv.v1.md"])
def test_a_name_that_is_a_path_is_refused(tmp_path: Path, name: str) -> None:
    """Names are literals in the calling code today. The check is here for the
    day one is not: joined onto a directory, `../config` reads whatever the
    process can reach."""
    with pytest.raises(PromptNotFoundError):
        load_prompt(name, "v1", directory=tmp_path)


def test_the_shipped_prompt_directory_is_where_the_loader_looks() -> None:
    """The default nothing passes, and so the one no other test exercises. A
    wrong parent here would not be noticed until the first real prompt failed
    to load in prod."""
    assert PROMPT_DIRECTORY.is_dir()
    assert PROMPT_DIRECTORY.name == "prompts"
