"""Turning pydantic's validation messages into sentences a person can act on.

Pydantic writes for whoever is holding the schema: "String should have at least
1 character" names the type, the constraint and the number, and says nothing
about what the person filling the form should do. The field name already tells
the client *which* input to highlight, so all this has to supply is what to
write under it.

**Only the messages pydantic generates are rewritten here.** Anything a
`field_validator` raises is already a sentence somebody wrote on purpose —
"must be at least the minimum salary" — and passes through untouched.
"""

from collections.abc import Callable, Mapping
from typing import Any

# What pydantic puts in front of a message raised by a custom validator:
# "Value error, must be at least the minimum salary". The first half names the
# kind of error for a developer; the second half is the sentence a form shows
# next to the field, and it is the whole message the client should get.
_VALIDATOR_PREFIXES = ("Value error, ", "Assertion error, ")

_REQUIRED = "This is required."


def _at_least_characters(ctx: Mapping[str, Any]) -> str:
    """A minimum of one character is not a length rule, it is "fill this in" —
    which is the one every form hits, and the one pydantic words worst."""
    minimum = ctx.get("min_length")
    if minimum is None or minimum <= 1:
        return _REQUIRED
    return f"Use at least {minimum} characters."


def _at_most_characters(ctx: Mapping[str, Any]) -> str:
    maximum = ctx.get("max_length")
    return "This is too long." if maximum is None else f"Use at most {maximum} characters."


def _at_least_items(ctx: Mapping[str, Any]) -> str:
    minimum = ctx.get("min_length") or ctx.get("actual_length")
    return _REQUIRED if minimum is None else f"Add at least {minimum}."


def _at_most_items(ctx: Mapping[str, Any]) -> str:
    maximum = ctx.get("max_length")
    return "This is too long." if maximum is None else f"Add at most {maximum}."


def _not_below(ctx: Mapping[str, Any]) -> str:
    floor = ctx.get("ge")
    # Zero is the floor almost every number here has, and "cannot be negative"
    # is what the person actually did wrong.
    if floor is not None and float(floor) == 0:
        return "Cannot be negative."
    return "This is too small." if floor is None else f"Must be {floor} or more."


def _above(ctx: Mapping[str, Any]) -> str:
    floor = ctx.get("gt")
    return "This is too small." if floor is None else f"Must be more than {floor}."


def _not_above(ctx: Mapping[str, Any]) -> str:
    ceiling = ctx.get("le")
    return "This is too large." if ceiling is None else f"Must be {ceiling} or less."


def _below(ctx: Mapping[str, Any]) -> str:
    ceiling = ctx.get("lt")
    return "This is too large." if ceiling is None else f"Must be less than {ceiling}."


def _one_of(ctx: Mapping[str, Any]) -> str:
    expected = ctx.get("expected")
    return "Choose one of the options." if not expected else f"Choose one of: {expected}."


# Keyed on pydantic's own error `type`, which is the stable, documented handle
# on what went wrong — matching on the English message would break the day
# pydantic rewords one.
_BY_TYPE: dict[str, Callable[[Mapping[str, Any]], str]] = {
    "missing": lambda _: _REQUIRED,
    "string_type": lambda _: _REQUIRED,
    "none_required": lambda _: "Leave this empty.",
    "string_too_short": _at_least_characters,
    "string_too_long": _at_most_characters,
    "too_short": _at_least_items,
    "too_long": _at_most_items,
    "greater_than_equal": _not_below,
    "greater_than": _above,
    "less_than_equal": _not_above,
    "less_than": _below,
    "int_parsing": lambda _: "Enter a whole number.",
    "int_type": lambda _: "Enter a whole number.",
    "int_from_float": lambda _: "Enter a whole number.",
    "float_parsing": lambda _: "Enter a number.",
    "float_type": lambda _: "Enter a number.",
    "decimal_parsing": lambda _: "Enter a number.",
    "decimal_type": lambda _: "Enter a number.",
    "decimal_max_places": lambda ctx: f"Use at most {ctx.get('decimal_places', 2)} decimal places.",
    "bool_parsing": lambda _: "Must be yes or no.",
    "uuid_parsing": lambda _: "This is not a valid id.",
    "datetime_parsing": lambda _: "This is not a valid date and time.",
    "date_parsing": lambda _: "This is not a valid date.",
    "enum": _one_of,
    "literal_error": _one_of,
    "string_pattern_mismatch": lambda _: "This is not in the expected format.",
    "extra_forbidden": lambda _: "This is not a field we accept.",
    "json_invalid": lambda _: "We could not read this request.",
}


def without_kind_prefix(message: str) -> str:
    """The part of a custom validator's message written for the person."""
    for prefix in _VALIDATOR_PREFIXES:
        if message.startswith(prefix):
            return message.removeprefix(prefix)
    return message


def field_message(error: Mapping[str, Any]) -> str:
    """What to write under the input this error is about.

    Falls back to pydantic's own wording for a type nothing here knows about:
    an awkward sentence is still better than a blank, and a new pydantic
    version adding an error type must not make the message disappear.
    """
    raw = str(error.get("msg", ""))
    rewrite = _BY_TYPE.get(str(error.get("type", "")))
    if rewrite is None:
        return without_kind_prefix(raw)
    context = error.get("ctx")
    return rewrite(context if isinstance(context, Mapping) else {})
