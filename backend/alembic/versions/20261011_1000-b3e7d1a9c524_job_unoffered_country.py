"""jobs.unoffered_country

The country a JD named when it is not one an opening can be in (2026-10-11),
as an ISO 3166 code: the draft's form tells the HR we will reach out once it
is offered, and the owner dashboard counts it as interest. Null otherwise.

**Safe for a rolling deploy.** Nullable with no default, so Postgres adds the
column without rewriting the table; the previous release never names it.

Revision ID: b3e7d1a9c524
Revises: a6d1c8e4f273
Create Date: 2026-10-11 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b3e7d1a9c524"
down_revision: str | Sequence[str] | None = "a6d1c8e4f273"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("jobs", sa.Column("unoffered_country", sa.String(length=2), nullable=True))


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("jobs", "unoffered_country")
