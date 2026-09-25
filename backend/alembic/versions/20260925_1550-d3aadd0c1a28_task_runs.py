"""task_runs

What happened to every task on the queue (T42.1, D20): one row per task, from
being sent to its last attempt. The Redis stream forgets a message once it is
acknowledged, so this is the only record of one that ran.

**No personal data**: the task's name, the id it is about, its owner, its
state and timings, and an error's *type* — never its message, which can quote
a CV. Rows go after 30 days (T30's purge) and with the HR's account.

Purely additive — a new table nothing reads yet — so the previous release runs
against this schema unchanged, and `downgrade()` drops exactly what
`upgrade()` created. Nothing is slow: the table is empty while its constraints
and indexes are built.

Revision ID: d3aadd0c1a28
Revises: e4f7a1c9d2b8
Create Date: 2026-09-25 15:50:29.967378

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d3aadd0c1a28"
down_revision: str | Sequence[str] | None = "e4f7a1c9d2b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The foreign key takes a momentary lock on `hr_users`. Fail fast and be
    # retried rather than queue every sign-in behind this migration.
    op.execute("SET LOCAL lock_timeout = '5s'")

    op.create_table(
        "task_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("task_id", sa.Text(), nullable=False),
        sa.Column("task_name", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=True),
        sa.Column("hr_user_id", sa.Uuid(), nullable=True),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("attempt", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_type", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "state IN ('QUEUED', 'RUNNING', 'RETRYING', 'SUCCEEDED', 'FAILED')",
            name=op.f("ck_task_runs_state_set"),
        ),
        sa.ForeignKeyConstraint(
            ["hr_user_id"],
            ["hr_users.id"],
            name=op.f("fk_task_runs_hr_user_id_hr_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_runs")),
        sa.UniqueConstraint("task_id", name=op.f("uq_task_runs_task_id")),
    )
    # What the purge and the 24-hour counts read by.
    op.create_index("ix_task_runs_created_at", "task_runs", ["created_at"], unique=False)
    # The foreign key, so deleting an account does not scan this table.
    op.create_index(op.f("ix_task_runs_hr_user_id"), "task_runs", ["hr_user_id"], unique=False)


def downgrade() -> None:
    """Drops the table and the history in it, which nothing else needs."""
    op.drop_index(op.f("ix_task_runs_hr_user_id"), table_name="task_runs")
    op.drop_index("ix_task_runs_created_at", table_name="task_runs")
    op.drop_table("task_runs")
