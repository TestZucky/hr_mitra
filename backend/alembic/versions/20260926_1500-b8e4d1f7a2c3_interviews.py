"""interviews

One row per interview link sent to a candidate (D21): the hashed token, the
frozen questions, each attempt, the recording, the transcribed answers and the
result.

**A new table, so nothing running reads or locks anything.** Safe for a rolling
deploy: the previous release has no code that touches it.

**The partial unique index is what "one live link per candidate" is**: a
resend cancels the old row before inserting the new one, and two invites racing
each other fail on this rather than leave two links that both work.

Revision ID: b8e4d1f7a2c3
Revises: a6c2e9f14d07
Create Date: 2026-09-26 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b8e4d1f7a2c3"
down_revision: str | Sequence[str] | None = "a6c2e9f14d07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "interviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), server_default="INVITED", nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("email_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("questions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("attempts", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recording_uri", sa.Text(), nullable=True),
        sa.Column("recording_content_type", sa.Text(), nullable=True),
        sa.Column("question_marks", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("microphone_uri", sa.Text(), nullable=True),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("scored_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hr_user_id", sa.Uuid(), nullable=False),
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
            "status IN ('INVITED', 'COMPLETED', 'CANCELLED')", name=op.f("ck_interviews_status_set")
        ),
        sa.CheckConstraint(
            "result IN ('PASS', 'UNSURE', 'FAIL')", name=op.f("ck_interviews_result_set")
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_interviews_application_id_applications"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hr_user_id"],
            ["hr_users.id"],
            name=op.f("fk_interviews_hr_user_id_hr_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interviews")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_interviews_token_hash")),
    )
    op.create_index(
        op.f("ix_interviews_application_id"), "interviews", ["application_id"], unique=False
    )
    op.create_index(op.f("ix_interviews_hr_user_id"), "interviews", ["hr_user_id"], unique=False)
    op.create_index(
        "uq_interviews_live_per_application",
        "interviews",
        ["application_id"],
        unique=True,
        postgresql_where=sa.text("status = 'INVITED'"),
    )


def downgrade() -> None:
    """Drops every interview, recordings' names included — the objects in the
    bucket are left for the bucket's lifecycle rule. Reversible as schema only."""
    op.drop_table("interviews")
