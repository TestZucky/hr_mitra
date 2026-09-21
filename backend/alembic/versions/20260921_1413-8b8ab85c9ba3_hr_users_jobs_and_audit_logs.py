"""hr_users, jobs and audit_logs

The first three tables of `docs/database-schema.md`: the tenant, what it owns,
and the trail of what it did. Purely additive on an empty database, so there is
nothing here for a running instance to be incompatible with, and `downgrade()`
drops exactly what `upgrade()` created.

Revision ID: 8b8ab85c9ba3
Revises:
Create Date: 2026-09-21 14:13:01.111353

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "8b8ab85c9ba3"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # `hr_users.email` is CITEXT, so the type has to exist before the table
    # does. Cloud SQL ships citext and lets the instance owner install it.
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")

    op.create_table(
        "hr_users",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("company_name", sa.Text(), nullable=True),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hr_users")),
        sa.UniqueConstraint("email", name=op.f("uq_hr_users_email")),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("hr_user_id", sa.UUID(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=True),
        sa.Column("entity_id", sa.UUID(), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["hr_user_id"],
            ["hr_users.id"],
            name=op.f("fk_audit_logs_hr_user_id_hr_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(
        "ix_audit_logs_hr_user_id_created_at",
        "audit_logs",
        ["hr_user_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "jobs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("hr_user_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("requirements", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("requirements_status", sa.Text(), server_default="PENDING", nullable=False),
        sa.Column("status", sa.Text(), server_default="DRAFT", nullable=False),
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
            "requirements_status IN ('PENDING', 'READY', 'FAILED')",
            name=op.f("ck_jobs_requirements_status_set"),
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'OPEN', 'CLOSED')", name=op.f("ck_jobs_status_set")
        ),
        sa.ForeignKeyConstraint(
            ["hr_user_id"],
            ["hr_users.id"],
            name=op.f("fk_jobs_hr_user_id_hr_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jobs")),
    )
    op.create_index(op.f("ix_jobs_hr_user_id"), "jobs", ["hr_user_id"], unique=False)


def downgrade() -> None:
    """Drops all three tables, and with them every row in them.

    Reversible only in the sense that `upgrade()` will rebuild the schema. There
    is no way back to the data, so on an environment that holds any, the answer
    is a restore from backup or a fix rolled forward — not this.
    """
    op.drop_index(op.f("ix_jobs_hr_user_id"), table_name="jobs")
    op.drop_table("jobs")
    op.drop_index("ix_audit_logs_hr_user_id_created_at", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_table("hr_users")
    # Leaves the database as this revision found it. Without CASCADE, so it
    # fails loudly rather than quietly dropping a column some later migration
    # added in citext.
    op.execute("DROP EXTENSION IF EXISTS citext")
