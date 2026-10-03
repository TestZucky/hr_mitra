"""interviews.highlights, interviews.follow_ups

The model's good signs from a scored call, and the things to check with the
candidate before the next round (2026-10-03), each a short phrase, for the
result email's two boxes and the candidate page. Null on calls scored before.
What the candidate said, so retention blanks them with the summary.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names them.

Revision ID: c4d7a2e9f150
Revises: a91c5e3f7b20
Create Date: 2026-10-03 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c4d7a2e9f150"
down_revision: str | Sequence[str] | None = "a91c5e3f7b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("interviews", sa.Column("highlights", postgresql.JSONB(), nullable=True))
    op.add_column("interviews", sa.Column("follow_ups", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    """Forgets the two lists; the summary is unchanged."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("interviews", "follow_ups")
    op.drop_column("interviews", "highlights")
