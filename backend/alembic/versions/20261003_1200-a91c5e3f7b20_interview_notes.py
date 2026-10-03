"""interviews.notes

The app's own notes on a scored call (2026-10-03): off topic, salary, notice
period, the score against the bar, each a sentence, kept apart from the
model's summary so the page can list them instead of reading one run-on
paragraph. The summary still begins with them, as before. Null on calls scored
before. Personal data (salary, notice), so retention blanks it with the summary.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names it.

Revision ID: a91c5e3f7b20
Revises: e6b3d8f2a714
Create Date: 2026-10-03 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a91c5e3f7b20"
down_revision: str | Sequence[str] | None = "e6b3d8f2a714"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("interviews", sa.Column("notes", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    """Forgets the separate notes; the summary still carries them."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("interviews", "notes")
