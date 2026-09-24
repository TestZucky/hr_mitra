"""drop jobs.prescreen_questions

The contract half of moving pre-screening questions from the opening to the
candidate. c2b8e5f1a946 added `applications.prescreen_questions` and the
release that shipped it stopped mapping this column, so nothing running reads
or writes it.

**What is lost:** the per-opening questions written before the move. Nothing
shows them any more — the candidate page writes its own, per candidate, when
the HR asks — so there is nothing to export first.

**Safe for a rolling deploy** only because the previous release already does
not map the column; a release that still did would fail on it. Dropping a
column is a catalogue change and takes a brief ACCESS EXCLUSIVE lock, bounded
by the lock timeout below.

Revision ID: e4f7a1c9d2b8
Revises: c2b8e5f1a946
Create Date: 2026-09-25 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e4f7a1c9d2b8"
down_revision: str | Sequence[str] | None = "c2b8e5f1a946"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("jobs", "prescreen_questions")


def downgrade() -> None:
    """Puts the column back, empty. The questions it held are not restored —
    nothing reads them, and per-candidate questions replaced them."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "jobs",
        sa.Column("prescreen_questions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
