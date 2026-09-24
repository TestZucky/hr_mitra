"""jobs.min_match_percent

Every opening's strictness bar (T39.2, D17): the match % a candidate needs to
count as meeting it. A filter, never a decision.

**NOT NULL with a constant default of 60**, so every existing opening gets the
bar a new one starts with. Since PostgreSQL 11 a constant default is kept in
the catalogue rather than written into every row, so this does not rewrite
`jobs` — and `jobs` is tens of rows per HR in any case.

**Safe for a rolling deploy.** The previous release never names the column, so
its inserts take the default and its reads ignore it.

Revision ID: f5c1a8d3b246
Revises: d3a9c7e2f158
Create Date: 2026-09-24 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f5c1a8d3b246"
down_revision: str | Sequence[str] | None = "d3a9c7e2f158"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "jobs",
        sa.Column(
            "min_match_percent", sa.SmallInteger(), server_default=sa.text("60"), nullable=False
        ),
    )
    # By hand, like `salary_range`: autogenerate does not see a CheckConstraint
    # in `__table_args__`.
    op.create_check_constraint(
        "min_match_percent_range", "jobs", "min_match_percent BETWEEN 0 AND 100"
    )


def downgrade() -> None:
    """Drops the bar from every opening. The screenings and their % stay;
    only the filter they were compared with goes."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_jobs_min_match_percent_range"), "jobs", type_="check")
    op.drop_column("jobs", "min_match_percent")
