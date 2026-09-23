"""Password hashing. No database: this is a pure function either way."""

import pytest

from app.features.hr_users.passwords import (
    MIN_PASSWORD_LENGTH,
    PASSWORD_RULES,
    hash_password,
    unmet_rules,
    verify_password,
)
from tests.database import PHRASE


def test_a_hash_is_argon2id_and_is_not_the_password() -> None:
    """The one mistake that matters: storing something reversible."""
    stored = hash_password(PHRASE)

    assert stored.startswith("$argon2id$")
    assert PHRASE not in stored


def test_the_same_password_hashes_differently_every_time() -> None:
    """Salted, so two HRs who pick the same password do not have the same row,
    and a stolen table cannot be attacked with one rainbow table."""
    assert hash_password(PHRASE) != hash_password(PHRASE)


def test_the_right_password_verifies_and_a_wrong_one_does_not() -> None:
    stored = hash_password(PHRASE)

    assert verify_password(stored, PHRASE)
    assert not verify_password(stored, "correct horse battery stapl")
    assert not verify_password(stored, "")


def test_a_hash_that_cannot_be_parsed_is_a_refusal_not_a_crash() -> None:
    """A corrupted or hand-edited column must fail the login, not the request.
    argon2 raises a `ValueError` for this, not a verification error, so it is
    the case most easily left uncaught."""
    assert not verify_password("not-a-hash", PHRASE)
    assert not verify_password("", PHRASE)


@pytest.mark.parametrize(
    ("password", "unmet"),
    [
        ("Str0ng-Enough", []),
        ("short1A!", []),
        ("Sh0rt!", ["length"]),
        ("alllowercase1!", ["uppercase"]),
        ("ALLUPPERCASE1!", ["lowercase"]),
        ("NoDigitsHere!", ["digit"]),
        ("NoSymbolsHere1", ["special"]),
        ("abc", ["length", "uppercase", "digit", "special"]),
    ],
)
def test_every_rule_a_password_fails_is_reported_at_once(password: str, unmet: list[str]) -> None:
    """All of them, not the first: a form told one requirement per attempt is a
    form somebody submits five times."""
    assert [rule.key for rule in unmet_rules(password)] == unmet


def test_the_rules_are_written_for_the_person_who_has_to_satisfy_them() -> None:
    """They are shipped to the signup form as-is, so the labels are UI copy and
    not identifiers — which is why the form does not write its own."""
    assert [rule.label for rule in PASSWORD_RULES] == [
        f"At least {MIN_PASSWORD_LENGTH} characters",
        "A lowercase letter (a-z)",
        "An uppercase letter (A-Z)",
        "A number (0-9)",
        "A symbol (!, @, #, \u2026)",
    ]
