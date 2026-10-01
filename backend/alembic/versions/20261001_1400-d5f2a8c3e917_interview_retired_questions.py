"""interviews.retired_questions

The technical questions earlier attempts of a link asked (2026-10-01). A
restart gets new technical questions, written to avoid every one in here, so
a candidate cannot hear the questions on one attempt, hang up, and come back
with rehearsed answers. Null until a link is restarted after a call.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names it.

Revision ID: d5f2a8c3e917
Revises: a7d3f1c8e240
Create Date: 2026-10-01 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "d5f2a8c3e917"
down_revision: str | Sequence[str] | None = "a7d3f1c8e240"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "interviews",
        sa.Column("retired_questions", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    """Forgets what earlier attempts asked. The questions links ask now stay."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("interviews", "retired_questions")
