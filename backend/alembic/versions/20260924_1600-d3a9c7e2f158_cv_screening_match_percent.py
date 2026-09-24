"""cv_screenings.match_percent

How much of the opening's own requirements a screening found (T39.1, D17):
arithmetic the policy does after it decides, stored beside the decision so the
lists and the HR's strictness bar (T39.2) can read it without recomputing.

**Nullable, and left null on every existing row.** A screening written before
T39 has no % because nothing computed one, and inventing one now from its
stored lists would need the opening's requirements as they were then, which
may have been edited since. Null reads as "no %", which is true.

**Safe for a rolling deploy.** Adding a nullable column with no default is a
catalogue change, not a rewrite, and the previous release neither writes nor
reads it. The CHECK is validated against a column that is null in every row.

Revision ID: d3a9c7e2f158
Revises: b7d2e5a1f083
Create Date: 2026-09-24 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d3a9c7e2f158"
down_revision: str | Sequence[str] | None = "b7d2e5a1f083"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("cv_screenings", sa.Column("match_percent", sa.SmallInteger(), nullable=True))
    # By hand, like `salary_range`: autogenerate does not see a CheckConstraint
    # in `__table_args__`.
    op.create_check_constraint(
        "match_percent_range", "cv_screenings", "match_percent BETWEEN 0 AND 100"
    )


def downgrade() -> None:
    """Drops the column and its check, losing the % of every screening since.

    Reversible as schema, not as data: the decisions and their lists are
    untouched, and a later upgrade brings the column back empty.
    """
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_cv_screenings_match_percent_range"), "cv_screenings", type_="check")
    op.drop_column("cv_screenings", "match_percent")
