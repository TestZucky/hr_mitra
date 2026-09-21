"""Hashing and checking an HR's password.

Here rather than in `app/core/` because `password_hash` is a column on
`hr_users` and this is the only feature that reads it. It moves down to core
the day a second one needs it.
"""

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
