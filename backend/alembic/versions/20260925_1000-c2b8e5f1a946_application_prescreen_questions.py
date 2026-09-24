"""applications.prescreen_questions

The questions an HR can ask one candidate on a first call, `{category, text}`,
5 to 10 of them, written from that candidate's CV and the opening when the HR
asks for them. JSONB like `cv_parsed_data`, because nothing queries across it.

They used to be the opening's (`jobs.prescreen_questions`, a7e4d2c9b153), the
same for everybody it screened. That column is left in place and no longer
read or written: dropping it is a later release's, once no running instance
maps it.

**Nullable, no default, and null on every existing application.** Null means
"not written yet", which is true of all of them until the HR asks; an empty
list would claim there is nothing to ask.

**Safe for a rolling deploy.** A nullable column with no default is a catalogue
change, and the previous release neither writes nor reads it.

Revision ID: c2b8e5f1a946
Revises: a7e4d2c9b153
Create Date: 2026-09-25 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c2b8e5f1a946"
down_revision: str | Sequence[str] | None = "a7e4d2c9b153"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "applications",
        sa.Column("prescreen_questions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    """Drops every candidate's questions. The HR can ask for them again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("applications", "prescreen_questions")
