"""cv_screenings.score_breakdown, cv_screenings.must_have_percent

The CV score part by part (2026-10-02): each part's weight and points, the
items behind it with their quotes, the flags beside it, and the rubric it was
scored with. `match_percent` stays, as its total. `must_have_percent` is the
share of the must-have points earned, its own column because the lists filter
by standing in SQL, and below `scoring.MUST_HAVE_GATE` the bar never passes.
Both are null for a screening with nothing to score and every one before this.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names it.

Revision ID: a4e8b1c7d926
Revises: f3a9c2d4b815
Create Date: 2026-10-02 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a4e8b1c7d926"
down_revision: str | Sequence[str] | None = "f3a9c2d4b815"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("cv_screenings", sa.Column("score_breakdown", postgresql.JSONB(), nullable=True))
    op.add_column("cv_screenings", sa.Column("must_have_percent", sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    """Forgets the breakdowns. Every screening keeps its match %."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("cv_screenings", "must_have_percent")
    op.drop_column("cv_screenings", "score_breakdown")
