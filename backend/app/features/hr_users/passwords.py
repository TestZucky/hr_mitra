"""Hashing and checking an HR's password.

Here rather than in `app/core/` because `password_hash` is a column on
`hr_users` and this is the only feature that reads it. It moves down to core
the day a second one needs it.
"""

import string
from collections.abc import Callable
from typing import NamedTuple

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# Argon2id at the library's own defaults, which are above the OWASP minimum and
# are raised by new releases of argon2-cffi as hardware moves — a number pinned
# here would be a number nobody revisits. A stored hash carries the parameters
# it was made with, so raising them does not invalidate existing passwords.
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """The encoded hash to store, salt and parameters included.

    Deliberately slow — it is the only thing standing between a stolen database
    and every account in it, so the cost is the feature.
    """
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Whether the password matches. Never raises for a wrong password.

    A hash argon2 cannot parse is a mismatch too — `InvalidHashError` is a
    `ValueError`, not a `VerificationError`, so it needs naming separately or a
    corrupted column would 500 the login instead of refusing it.
    """
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# Short passwords are the ones that get guessed. Eight is the floor every
# guideline agrees on.
MIN_PASSWORD_LENGTH = 8

# Long enough for any passphrase a person types, short enough that nobody can
# hand Argon2 a megabyte to chew on. Argon2 itself has no length limit, so this
# is the only thing standing between a signup form and a CPU bill.
MAX_PASSWORD_LENGTH = 1024

_SPECIALS = frozenset(string.punctuation)


class PasswordRule(NamedTuple):
    """One thing a new password must have, and how it is written on screen.

    `label` is the wording the signup form ticks off as the person types, and
    it is shipped to the client (`GET /auth/password-rules`) rather than
    written out again there: a rule the server enforces and a rule the form
    shows have to be the same rule, and two copies of a list drift.
    """

    key: str
    label: str
    holds: Callable[[str], bool]


def _has_length(password: str) -> bool:
    return len(password) >= MIN_PASSWORD_LENGTH


def _has_lowercase(password: str) -> bool:
    return any(character.islower() for character in password)


def _has_uppercase(password: str) -> bool:
    return any(character.isupper() for character in password)


def _has_digit(password: str) -> bool:
    return any(character.isdigit() for character in password)


def _has_special(password: str) -> bool:
    return any(character in _SPECIALS for character in password)


# **The order is the order they are read in**, which is why this is a tuple and
# not a dict: the form renders them top to bottom as a checklist, and a rule
# that moves between releases makes a familiar list unfamiliar.
PASSWORD_RULES: tuple[PasswordRule, ...] = (
    PasswordRule("length", f"At least {MIN_PASSWORD_LENGTH} characters", _has_length),
    PasswordRule("lowercase", "A lowercase letter (a-z)", _has_lowercase),
    PasswordRule("uppercase", "An uppercase letter (A-Z)", _has_uppercase),
    PasswordRule("digit", "A number (0-9)", _has_digit),
    PasswordRule("special", "A symbol (!, @, #, …)", _has_special),
)


def unmet_rules(password: str) -> list[PasswordRule]:
    """Which of `PASSWORD_RULES` this password does not satisfy, in order.

    All of them, rather than the first — a form that reveals one requirement
    per attempt is a form somebody submits five times. The client shows the
    same list live as they type; this is what actually decides.
    """
    return [rule for rule in PASSWORD_RULES if not rule.holds(password)]
