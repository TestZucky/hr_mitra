"""interviews.allowance_released_at

When a link stopped holding the AI phone screen it was paid with (2026-09-29):
given back because nobody ever started a call on it (it expired, its opening
was closed, or the HR decided first), or moved to the link that replaced it.
Null while the link holds its screen, and for every link a call was started
on, which spent it.

What makes a give-back happen once: a row with this set is never given back
again, however many times the sweep or a cancel reaches it.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names it.

Revision ID: e2b6c9f4a157
Revises: c4e8a2b7d913
Create Date: 2026-09-29 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e2b6c9f4a157"
down_revision: str | Sequence[str] | None = "c4e8a2b7d913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "interviews",
        sa.Column("allowance_released_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Forgets which links gave their screen back. The screens given back stay
    given back."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("interviews", "allowance_released_at")
