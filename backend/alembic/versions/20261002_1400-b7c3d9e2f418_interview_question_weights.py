"""interviews.question_weights

Each question's points out of 100, aligned with `questions`, saved when the
link is made (2026-10-02, `scoring.INTERVIEW_WEIGHTS`), so the call is scored
out of 100 by the weights it was made with. Null on older links, which are
scored on the plain average as before.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names it.

Revision ID: b7c3d9e2f418
Revises: a4e8b1c7d926
Create Date: 2026-10-02 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b7c3d9e2f418"
down_revision: str | Sequence[str] | None = "a4e8b1c7d926"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("interviews", sa.Column("question_weights", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    """Forgets the weights; those links are scored on the average again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("interviews", "question_weights")
