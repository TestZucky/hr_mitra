"""free plan usage by person

The free plan's counters move from the account to the person: a new
`free_plan_usage` table keyed by `hr_users.email_key`, the address in one
form and hashed. Deleting an account and signing up again, or a second
address for the same inbox (`name+x@`, Gmail's dots), lands on the same row
with the numbers already on it.

**Expand only.** `hr_users.cvs_used`, `jobs_used` and `ai_calls_used` stay,
unread, so the previous release keeps working while this one rolls out; a
later release drops them. The new table starts from their sum per person,
since two accounts on one inbox each had a plan and have used both.

`email_key` is added nullable, filled from the addresses here, then made NOT
NULL. `hr_users` is small; the backfill is one pass. `downgrade()` drops what
`upgrade()` added; the old counters were never touched.

Revision ID: e7b41c9d2a60
Revises: c3a9e5d17b20
Create Date: 2026-09-28 01:00:00.000000

"""

import hashlib
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e7b41c9d2a60"
down_revision: str | Sequence[str] | None = "c3a9e5d17b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _key_of(email: str) -> str:
    """A copy of `app/features/hr_users/email_key.py` as it was when this ran,
    so a later change to that module cannot change what this migration did."""
    local, _, domain = email.strip().lower().rpartition("@")
    local = local.split("+", 1)[0]
    if domain in ("gmail.com", "googlemail.com"):
        local, domain = local.replace(".", ""), "gmail.com"
    return hashlib.sha256(f"{local}@{domain}".encode()).hexdigest()


def upgrade() -> None:
    # A column on `hr_users`, which every request reads: fail fast and be
    # retried rather than queue sign-ins behind this.
    op.execute("SET LOCAL lock_timeout = '5s'")

    op.create_table(
        "free_plan_usage",
        sa.Column("email_key", sa.String(length=64), nullable=False),
        sa.Column("cvs_used", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("jobs_used", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("ai_calls_used", sa.Integer(), server_default=sa.text("0"), nullable=False),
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
        sa.PrimaryKeyConstraint("email_key", name=op.f("pk_free_plan_usage")),
    )
    op.add_column("hr_users", sa.Column("email_key", sa.String(length=64), nullable=True))

    connection = op.get_bind()
    for hr_user_id, email in connection.execute(sa.text("SELECT id, email FROM hr_users")):
        connection.execute(
            sa.text("UPDATE hr_users SET email_key = :key WHERE id = :id"),
            {"key": _key_of(email), "id": hr_user_id},
        )
    op.alter_column("hr_users", "email_key", nullable=False)
    op.create_index(op.f("ix_hr_users_email_key"), "hr_users", ["email_key"], unique=False)

    op.execute(
        """
        INSERT INTO free_plan_usage (email_key, cvs_used, jobs_used, ai_calls_used)
        SELECT email_key, sum(cvs_used), sum(jobs_used), sum(ai_calls_used)
        FROM hr_users GROUP BY email_key
        """
    )


def downgrade() -> None:
    """Drops the table and the key; the previous release reads the account's
    own counters, which this migration never changed."""
    op.drop_index(op.f("ix_hr_users_email_key"), table_name="hr_users")
    op.drop_column("hr_users", "email_key")
    op.drop_table("free_plan_usage")
