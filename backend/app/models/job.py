from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, column
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TimestampMixin, uuid7


class JobStatus(StrEnum):
    """Where an opening is in its life. A row in `jobs` is a job; work on the
    Redis queue is always a task, never a job."""

    DRAFT = "DRAFT"
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class RequirementsStatus(StrEnum):
    """Whether the requirements have been extracted from the JD yet (T13)."""

    PENDING = "PENDING"
    READY = "READY"
    FAILED = "FAILED"


def _allowed_values(name: str, values: type[StrEnum]) -> CheckConstraint:
    """A CHECK rather than a native enum type: adding a value to a PostgreSQL
    enum is an `ALTER TYPE` that cannot run in a transaction, while a CHECK is
    dropped and recreated in an ordinary migration."""
    return CheckConstraint(column(name).in_([value.value for value in values]), name=f"{name}_set")


class Job(TimestampMixin, Base):
    """An opening the HR is hiring for, created by pasting the job description."""

    __tablename__ = "jobs"
    __table_args__ = (
        _allowed_values("status", JobStatus),
        _allowed_values("requirements_status", RequirementsStatus),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)

    # The owner, and what every query filters on. Indexed because PostgreSQL
    # does not index a foreign key for you, and an unindexed one also makes
    # deleting the parent scan this whole table.
    hr_user_id: Mapped[UUID] = mapped_column(
        # The jobs are the HR's own data: when the account goes, they go with it.
        ForeignKey("hr_users.id", ondelete="CASCADE"),
        index=True,
    )

    title: Mapped[str]
    description: Mapped[str]

    # Extracted from the description by T13 and editable by the HR afterwards.
    requirements: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    requirements_status: Mapped[str] = mapped_column(server_default=RequirementsStatus.PENDING)

    status: Mapped[str] = mapped_column(server_default=JobStatus.DRAFT)
