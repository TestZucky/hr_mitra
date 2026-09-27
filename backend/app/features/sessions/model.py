from datetime import datetime
from uuid import UUID

from sqlalchemy import LargeBinary, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Owned, uuid7


class Session(Owned, Base):
    """One sign-in, revocable on the server (D4).

    One HR has many: a laptop and a phone are two rows, and signing out of one
    leaves the other alone. Rows here are the reason logging out means
    something, a signed token could not be taken back.

    Carries `Owned` like every other table hanging off an HR, but it is the one
    whose main read cannot go through `Scope`: looking a session up by its
    token is what *establishes* who the caller is. See `repository.py`.
    """

    __tablename__ = "sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)

    # Only ever the hash. The token itself is shown to the browser once and
    # never stored, so a leaked database backup cannot be used to sign in as
    # anybody. `bytea` rather than text: it is 32 raw bytes, not a string.
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)

    # No `updated_at`: the only change a row ever sees is being revoked, and
    # `revoked_at` says when that was more precisely than a generic timestamp.
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # When it stops working even if nobody signs out. Indexed for the sweep
    # that deletes dead rows (T30); nothing reads it that way yet.
    expires_at: Mapped[datetime] = mapped_column(index=True)

    # Null while the session is live. Kept rather than deleted so that "when
    # did this session end" is answerable after the fact.
    revoked_at: Mapped[datetime | None]

    # Whether this session was opened through the emailed code as well as the
    # password (D22). **`/admin` asks for it**, rather than trusting that any
    # session belonging to an owner's address came that way: a session opened
    # before the address was on `OWNER_EMAILS`, or by any path added later,
    # would otherwise carry an owner's reach on a password alone.
    second_factor: Mapped[bool] = mapped_column(server_default=false())
