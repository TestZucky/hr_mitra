"""applications.overridden_at

When the HR moved on a candidate the AI had rejected (2026-09-29): a CV the
analysis rejected, into the telephonic round, or a candidate the AI interview
rejected, to shortlisted. Kept on the row so the candidate page can say the
step was the HR's, against the AI, however long ago it was taken.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names the column, and no row has been overridden before it exists.

Revision ID: a6d3f1c8e920
Revises: 5b9e2d7c4a18
Create Date: 2026-09-29 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a6d3f1c8e920"
down_revision: str | Sequence[str] | None = "5b9e2d7c4a18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "applications", sa.Column("overridden_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Forgets which moves were overrides; the moves themselves stand, and the
    audit trail still names each one."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("applications", "overridden_at")
