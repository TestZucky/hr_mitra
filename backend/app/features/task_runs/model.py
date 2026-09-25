from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, SmallInteger, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, allowed_values


class TaskState(StrEnum):
    """Where one task is. QUEUED once sent, RUNNING while a worker has it,
    RETRYING while a failed attempt waits for its next one, then SUCCEEDED or
    FAILED for good."""

    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    RETRYING = "RETRYING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class TaskRun(TimestampMixin, Base):
    """One task on the queue, from being sent to its last attempt (D20).

    **One row per task, not per attempt**: a retry keeps its task id, so the
    row is updated as it goes and `attempt` says how far it got. The stream
    forgets a message once it is acknowledged, which is why this exists.

    **No personal data.** The task, the id it is about, its owner, and the
    *type* of an error — never an exception's message, which can quote a CV.
    Stack traces are in Sentry. Kept 30 days (T30's purge).

    Not `Owned`: the purge belongs to nobody, so `hr_user_id` is nullable. It
    cascades with the account, since a row about an HR who has gone has
    nothing left to explain.
    """

    __tablename__ = "task_runs"
    __table_args__ = (
        allowed_values("state", TaskState),
        # What the purge and the 24-hour counts read by.
        Index("ix_task_runs_created_at", "created_at"),
    )

    # `bigint` identity, like `audit_logs`: many rows, nothing points at them,
    # and newest first is `id` descending.
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)

    # taskiq's own id, which a retry keeps — the key every update finds the
    # row by. Text because it is taskiq's to shape.
    task_id: Mapped[str] = mapped_column(unique=True)
    task_name: Mapped[str]

    # The application or the opening the task is about; null for the purge.
    # No foreign key: it points at one of two tables, and a row here outlives
    # an erased application by design.
    subject_id: Mapped[UUID | None]
    hr_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("hr_users.id", ondelete="CASCADE"), index=True
    )

    state: Mapped[str]
    attempt: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))

    # Null when the send was not seen — the purge is sent by the scheduler,
    # which records nothing, so its row starts when a worker picks it up.
    queued_at: Mapped[datetime | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    duration_ms: Mapped[int | None]
    # `ValueError`, `TimeoutError` — the class name and nothing else.
    error_type: Mapped[str | None]
