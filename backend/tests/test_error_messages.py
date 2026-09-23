"""What a validation message says by the time it reaches a form.

The field name tells a client *which* input to highlight; this is about what it
writes under it. Pydantic writes for whoever is holding the schema — "String
should have at least 1 character" names the type, the constraint and the
number, and says nothing about what to do — so the sentence under the input is
rewritten from the error's `type`, which is the stable handle on what went
wrong.

Anything a `field_validator` raises is already a sentence somebody wrote on
purpose and only has pydantic's kind-of-error prefix taken off it.
"""

from typing import Any

import pytest

from app.core.validation_messages import field_message, without_kind_prefix


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # What a `field_validator` raising `ValueError` produces.
        ("Value error, must be at least the minimum salary", "must be at least the minimum salary"),
        ("Assertion error, must be a working day", "must be a working day"),
        # Only at the start, and only the whole prefix.
        ("Not a Value error, honestly", "Not a Value error, honestly"),
        ("Value error,no space after the comma", "Value error,no space after the comma"),
        ("", ""),
    ],
)
def test_only_the_kind_of_error_is_taken_off_a_custom_message(raw: str, expected: str) -> None:
    assert without_kind_prefix(raw) == expected


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        # The one every form hits. A minimum of one character is not a length
        # rule — it is "fill this in", and that is what the person has to do.
        (
            {
                "type": "string_too_short",
                "msg": "String should have at least 1 character",
                "ctx": {"min_length": 1},
            },
            "This is required.",
        ),
        (
            {
                "type": "string_too_short",
                "msg": "String should have at least 8 characters",
                "ctx": {"min_length": 8},
            },
            "Use at least 8 characters.",
        ),
        ({"type": "missing", "msg": "Field required"}, "This is required."),
        (
            {
                "type": "string_too_long",
                "msg": "String should have at most 200 characters",
                "ctx": {"max_length": 200},
            },
            "Use at most 200 characters.",
        ),
        # Zero is the floor almost every number in this API has, and "cannot be
        # negative" is what the person actually did wrong.
        (
            {
                "type": "greater_than_equal",
                "msg": "Input should be greater than or equal to 0",
                "ctx": {"ge": 0},
            },
            "Cannot be negative.",
        ),
        (
            {
                "type": "less_than_equal",
                "msg": "Input should be less than or equal to 999.99",
                "ctx": {"le": "999.99"},
            },
            "Must be 999.99 or less.",
        ),
        (
            {"type": "decimal_parsing", "msg": "Input should be a valid decimal"},
            "Enter a number.",
        ),
        (
            {"type": "extra_forbidden", "msg": "Extra inputs are not permitted"},
            "This is not a field we accept.",
        ),
    ],
)
def test_pydantics_own_wording_is_rewritten_for_the_person(
    error: dict[str, Any], expected: str
) -> None:
    assert field_message(error) == expected


def test_a_custom_validators_sentence_survives_untouched() -> None:
    """The one message a person wrote on purpose is the one not to rewrite."""
    assert (
        field_message(
            {"type": "value_error", "msg": "Value error, must be at least the minimum salary"}
        )
        == "must be at least the minimum salary"
    )


def test_an_error_type_nothing_knows_about_keeps_pydantics_words() -> None:
    """An awkward sentence beats a blank one: a new pydantic version adding an
    error type must not make the message disappear."""
    assert (
        field_message({"type": "some_future_type", "msg": "Something is off"}) == "Something is off"
    )
