from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, func, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class AuditLog(Base):
    """One append-only line per security-relevant event.

    Never updated and never pointed at by anything, so the key is a `bigint`
    identity rather than a UUID: this is the highest-volume table in the product
    and eight bytes beats sixteen in every index that holds it.
    """

    __tablename__ = "audit_logs"
    # The only way this table is read: one HR's trail, newest first. It also
    # indexes the foreign key, which leads it — so `hr_user_id` needs no index
    # of its own for a delete of the parent row to stay cheap.
    __table_args__ = (Index("ix_audit_logs_hr_user_id_created_at", "hr_user_id", "created_at"),)

    # `always` rather than a serial default: nothing outside the database has
    # any business choosing an audit id.
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)

    # Null for an event with no known actor — a failed login for an address that
    # belongs to nobody. `SET NULL` rather than `CASCADE` because the trail is
    # the record that a deleted account did what it did; `metadata` deliberately
    # holds no personal data, so what survives here is safe to keep.
    hr_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("hr_users.id", ondelete="SET NULL"))

    action: Mapped[str]

    # What the action was done to, when it was done to something.
    entity_type: Mapped[str | None]
    entity_id: Mapped[UUID | None]

    # Whatever the action needs to be understood later — never personal data,
    # so this table survives a candidate deletion (T30). `{}` rather than null:
    # an event with nothing to add is not a different case to read.
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        # `metadata` is taken on a declarative class (it is the table registry),
        # so the attribute is spelled with the trailing underscore Python uses
        # for a reserved word. The column keeps the real name.
        "metadata",
        JSONB,
        server_default=text("'{}'::jsonb"),
    )

    ip_address: Mapped[str | None] = mapped_column(INET)

    # No `updated_at`: a row here is written once and never changed.
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
