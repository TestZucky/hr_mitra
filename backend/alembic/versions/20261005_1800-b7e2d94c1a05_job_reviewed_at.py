"""jobs.reviewed_at

When the HR confirmed an opening's form (2026-10-05). An opening made from a
JD alone has none until the HR reviews the form read out of it: it counts
against no plan and cannot be published until then. Every opening made
before this went through the whole form, so they are all reviewed.

**Safe for a rolling deploy.** `now()` is stable, not volatile, so Postgres
adds the column without rewriting the table and stamps the existing rows with
this moment. The previous release never names the column, and the default
stamps its inserts too, which is right: it only makes openings through the
whole form.

Revision ID: b7e2d94c1a05
Revises: f3a8c1d5e962
Create Date: 2026-10-05 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b7e2d94c1a05"
down_revision: str | Sequence[str] | None = "f3a8c1d5e962"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "jobs",
        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Forgets which drafts were never reviewed: the previous release treats
    them as ordinary drafts, with whatever the JD filled in."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("jobs", "reviewed_at")
