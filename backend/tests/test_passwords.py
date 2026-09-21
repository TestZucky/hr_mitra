"""Password hashing. No database: this is a pure function either way."""

from app.features.hr_users.passwords import hash_password, verify_password

# Not named `PASSWORD`: ruff reads that as a credential left in the source.
PHRASE = "correct horse battery staple"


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
