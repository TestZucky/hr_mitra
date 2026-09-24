"""jobs.prescreen_questions

The questions an HR can ask on a first call (T39.4): `{category, text}`, 5 to
10 of them, written by the worker once the requirements are read. JSONB like
`requirements`, because nothing queries across it.

**Nullable, no default, and null on every existing opening.** Null means "not
written yet", which is true of all of them until their description is next
read; an empty list would claim there is nothing to ask.

**Safe for a rolling deploy.** A nullable column with no default is a catalogue
change, and the previous release neither writes nor reads it.

Revision ID: a7e4d2c9b153
Revises: f5c1a8d3b246
Create Date: 2026-09-24 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a7e4d2c9b153"
down_revision: str | Sequence[str] | None = "f5c1a8d3b246"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "jobs",
        sa.Column("prescreen_questions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    """Drops every opening's questions. They are written again the next time
    an opening's description is read."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("jobs", "prescreen_questions")
