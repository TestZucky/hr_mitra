"""jobs.max_hike_percent

The most an opening says it offers over a candidate's current salary, in
percent. The interviewer says this on a call instead of the pay band, so the
band never has to reach the candidate's browser (D21).

**Nullable, no backfill**: null means the interviewer notes the expectation
and does not negotiate. Guessing a cap for an existing opening would put a
number in the HR's mouth; the form prefills 30 for new ones.

**Safe for a rolling deploy.** Additive; the previous release never names the
column, so its inserts leave it null, which the CHECK allows.

Revision ID: a7d3f1c8e240
Revises: e2b6c9f4a157
Create Date: 2026-09-30 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7d3f1c8e240"
down_revision: str | Sequence[str] | None = "e2b6c9f4a157"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("jobs", sa.Column("max_hike_percent", sa.SmallInteger(), nullable=True))
    # By hand: autogenerate does not see a CheckConstraint in `__table_args__`.
    op.create_check_constraint(
        op.f("ck_jobs_max_hike_percent_range"), "jobs", "max_hike_percent BETWEEN 1 AND 200"
    )


def downgrade() -> None:
    """Drops every opening's cap: calls go back to noting the expectation."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_jobs_max_hike_percent_range"), "jobs", type_="check")
    op.drop_column("jobs", "max_hike_percent")
