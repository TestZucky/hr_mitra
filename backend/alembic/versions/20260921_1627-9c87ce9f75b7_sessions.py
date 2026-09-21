"""sessions

The fourth table of `docs/database-schema.md`: one row per sign-in, so that
signing out means something on the server rather than the browser promising to
forget (D4).

Purely additive — a new table nothing was reading a moment ago — so an instance
of the previous release keeps working against this schema unchanged, and
`downgrade()` drops exactly what `upgrade()` created. Fast on any volume: the
table is empty when the indexes are built, so nothing here takes a lock worth
measuring.

Revision ID: 9c87ce9f75b7
Revises: 8b8ab85c9ba3
Create Date: 2026-09-21 16:27:02.094334

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "9c87ce9f75b7"
down_revision: str | Sequence[str] | None = "8b8ab85c9ba3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        # `bytea`, holding a SHA-256 digest — the token itself is never stored,
        # so this table is of no use to whoever steals a copy of the database.
        # Unique because a token resolves to exactly one session.
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        # No default: the application decides how long a session lasts, and a
        # default here would be a second answer to that question.
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hr_user_id", sa.Uuid(), nullable=False),
        # CASCADE: the sessions are the account's own. Deleting an HR must not
        # leave rows behind that could still authenticate as them.
        sa.ForeignKeyConstraint(
            ["hr_user_id"],
            ["hr_users.id"],
            name=op.f("fk_sessions_hr_user_id_hr_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_sessions_token_hash")),
    )
    # For the sweep that deletes dead sessions (T30). It has no reader today —
    # the one in `docs/database-schema.md`, kept because that sweep is the only
    # way this table stops growing.
    op.create_index(op.f("ix_sessions_expires_at"), "sessions", ["expires_at"], unique=False)
    # Indexes the foreign key, which is what keeps deleting an HR from scanning
    # this whole table.
    op.create_index(op.f("ix_sessions_hr_user_id"), "sessions", ["hr_user_id"], unique=False)


def downgrade() -> None:
    """Drops the table, and with it every live session.

    Reversible as schema, not as state: everyone signed in is signed out, and
    `upgrade()` brings back an empty table. On an environment with real users
    that is a forced sign-out, not a data loss.
    """
    op.drop_index(op.f("ix_sessions_hr_user_id"), table_name="sessions")
    op.drop_index(op.f("ix_sessions_expires_at"), table_name="sessions")
    op.drop_table("sessions")
