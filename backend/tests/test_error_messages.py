"""What a validation message says by the time it reaches a form.

The field name tells a client *which* input to highlight; this is about what it
writes under it. Pydantic prefixes anything a custom validator raises with the
kind of error it was, and that half is for a developer reading a stack trace.
"""

import pytest

from app.core.error_handlers import field_message


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # What a `field_validator` raising `ValueError` produces.
        ("Value error, must be at least the minimum salary", "must be at least the minimum salary"),
        ("Assertion error, must be a working day", "must be a working day"),
        # Pydantic's own constraint messages are already written for a person
        # and have no prefix to take off.
        ("String should have at least 1 character", "String should have at least 1 character"),
        ("Field required", "Field required"),
        # Only at the start, and only the whole prefix.
        ("Not a Value error, honestly", "Not a Value error, honestly"),
        ("Value error,no space after the comma", "Value error,no space after the comma"),
        ("", ""),
    ],
)
def test_the_message_is_the_sentence_a_person_reads(raw: str, expected: str) -> None:
    assert field_message(raw) == expected
