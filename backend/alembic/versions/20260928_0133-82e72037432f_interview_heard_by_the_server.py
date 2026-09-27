"""interview heard by the server

What the server's own line into a live interview call heard (D21,
2026-09-28): the call's id as the server opened it, the candidate's words as
OpenAI heard them, and whether the line held. The interview is then scored
from this rather than from a recording the browser uploads, which a page can
be made to forge.

**Personal data**: `heard` is what the candidate said, like `answers`, and
goes with the row on erasure and in the retention purge.

Additive: four nullable columns and a CHECK on a column every existing row
has as NULL, so the previous release runs against this schema unchanged and
the constraint validates instantly. `downgrade()` drops them.

Revision ID: 82e72037432f
Revises: e7b41c9d2a60
Create Date: 2026-09-28 01:33:24.591363

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "82e72037432f"
down_revision: str | Sequence[str] | None = "e7b41c9d2a60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # `interviews` is read on every candidate page: fail fast and be retried
    # rather than queue those reads behind this.
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("interviews", sa.Column("call_id", sa.Text(), nullable=True))
    op.add_column(
        "interviews", sa.Column("heard", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    op.add_column("interviews", sa.Column("heard_state", sa.Text(), nullable=True))
    op.add_column("interviews", sa.Column("heard_until", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        op.f("ck_interviews_heard_state_set"),
        "interviews",
        "heard_state IN ('LISTENING', 'HEARD', 'LOST', 'TAMPERED')",
    )


def downgrade() -> None:
    """Drops what the server heard; the scores already made stay."""
    op.drop_constraint(op.f("ck_interviews_heard_state_set"), "interviews", type_="check")
    op.drop_column("interviews", "heard_until")
    op.drop_column("interviews", "heard_state")
    op.drop_column("interviews", "heard")
    op.drop_column("interviews", "call_id")
