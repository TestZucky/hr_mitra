"""jobs.needs_work_rights, jobs.sponsors_visa

Whether an opening's candidates must be allowed to work in its country, and
whether the employer sponsors a visa for one who is not (2026-10-11). A work
right, never a nationality. A candidate living elsewhere is flagged on the
screening and asked on the call.

**Safe for a rolling deploy.** Booleans with a constant default, which
Postgres adds without rewriting the table; the previous release never names
them.

Revision ID: c4f8a2d6e913
Revises: b3e7d1a9c524
Create Date: 2026-10-11 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c4f8a2d6e913"
down_revision: str | Sequence[str] | None = "b3e7d1a9c524"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "jobs",
        sa.Column("needs_work_rights", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "jobs",
        sa.Column("sponsors_visa", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("jobs", "sponsors_visa")
    op.drop_column("jobs", "needs_work_rights")
