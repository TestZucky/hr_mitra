"""interviews.photos

A few camera photos taken during an interview call, with the candidate's
consent (2026-09-29), so the hiring team can see who they spoke to and check
it is the person they meet later. Each item is `{uri, attempt, takenAt}`; the
files are in the bucket and go with the recording, on erasure and the purge.

**Nullable**: null is a call with no photos, which is also every interview
before this, and a camera the candidate did not have or turned down.

**Safe for a rolling deploy.** Additive; the previous release never names it.

Revision ID: c4e8a2b7d913
Revises: a6d3f1c8e920
Create Date: 2026-09-29 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c4e8a2b7d913"
down_revision: str | Sequence[str] | None = "a6d3f1c8e920"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "interviews",
        sa.Column("photos", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    """Forgets where the photos are. Their files stay in the bucket with
    nothing naming them, so delete them first if that matters."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("interviews", "photos")
