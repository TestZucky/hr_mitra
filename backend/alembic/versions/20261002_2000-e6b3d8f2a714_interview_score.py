"""interviews.score

The call's score out of 100 (2026-10-02), the number its result was decided
on, saved when it is scored so every screen shows that one number rather than
adding up rounded points. Null on calls scored before, and on links scored on
the older average out of 10.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names it.

Revision ID: e6b3d8f2a714
Revises: d4a7c2e9f531
Create Date: 2026-10-02 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e6b3d8f2a714"
down_revision: str | Sequence[str] | None = "d4a7c2e9f531"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("interviews", sa.Column("score", sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    """Forgets the saved scores; the screens add up the points again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("interviews", "score")
