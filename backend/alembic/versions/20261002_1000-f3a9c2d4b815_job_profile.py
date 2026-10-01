"""jobs.profile

What the role is beside what it requires (2026-10-02): responsibilities,
education, domain, seniority, employment type, the top of the experience
range, languages and the longest notice period accepted. Read out of the JD
with the requirements, corrected with them by the HR, fixed with them once the
opening is published. Null until read; openings read before this have none.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names it.

Revision ID: f3a9c2d4b815
Revises: d5f2a8c3e917
Create Date: 2026-10-02 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f3a9c2d4b815"
down_revision: str | Sequence[str] | None = "d5f2a8c3e917"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("jobs", sa.Column("profile", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    """Forgets the profiles read so far. The requirements stay."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("jobs", "profile")
