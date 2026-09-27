"""Who a free plan belongs to, as a key that outlives the account (D10).

The free plan is per person, and an address is how a person is known, but
not a stable one: `Priya.Sharma+hr@gmail.com` and `priyasharma@gmail.com` are
one inbox, and an account deleted and made again is the same person twice.
The key is the address brought to one form and hashed, so usage is counted
against the person rather than the row, and can be kept after the row goes
without keeping the address itself.

**Frozen**: changing the normal form changes every key, which hands every
existing HR a fresh plan. The migration that made the keys holds its own copy.
"""

import hashlib

# Providers that ignore dots in the local part. Everyone else may not, so the
# dots are kept for them.
_DOTLESS = {"gmail.com": "gmail.com", "googlemail.com": "gmail.com"}


def normalized(email: str) -> str:
    """Lower case, anything after a `+` dropped, and for Gmail the dots too."""
    local, _, domain = email.strip().lower().rpartition("@")
    local = local.split("+", 1)[0]
    if domain in _DOTLESS:
        local, domain = local.replace(".", ""), _DOTLESS[domain]
    return f"{local}@{domain}"


def key_of(email: str) -> str:
    """The normal form, hashed: 64 hex characters, never the address."""
    return hashlib.sha256(normalized(email).encode()).hexdigest()
