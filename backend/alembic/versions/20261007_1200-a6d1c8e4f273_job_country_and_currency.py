"""jobs.country, jobs.currency

The country an opening is in and the currency its pay is in (2026-10-07), so
an opening can be outside India. Every opening so far is in India, so existing
rows are set to IN and INR.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names these columns, so an opening it makes between this migration and
the new release starting is left null, which the new release reads as India
and rupees, what that release could only have meant. `jobs` is small, so the
backfill is one UPDATE.

Revision ID: a6d1c8e4f273
Revises: e8a3f5c7d912
Create Date: 2026-10-07 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a6d1c8e4f273"
down_revision: str | Sequence[str] | None = "e8a3f5c7d912"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("jobs", sa.Column("country", sa.String(length=2), nullable=True))
    op.add_column("jobs", sa.Column("currency", sa.String(length=3), nullable=True))
    op.execute("UPDATE jobs SET country = 'IN', currency = 'INR' WHERE country IS NULL")


def downgrade() -> None:
    """Forgets where each opening is. Safe only while every opening is in
    India: the bands of any other stay as numbers the old release reads as
    rupees."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("jobs", "currency")
    op.drop_column("jobs", "country")
