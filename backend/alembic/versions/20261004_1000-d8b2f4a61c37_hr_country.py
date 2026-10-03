"""hr_users.country

Where an HR hires (2026-10-03), as an ISO 3166 code: the AI phone screen's
voice and accent follow it. India for every account, existing ones included,
until another country is offered.

**Safe for a rolling deploy.** A constant default, so Postgres adds the
column without rewriting the table; the previous release never names it.

Revision ID: d8b2f4a61c37
Revises: c4d7a2e9f150
Create Date: 2026-10-04 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d8b2f4a61c37"
down_revision: str | Sequence[str] | None = "c4d7a2e9f150"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "hr_users",
        sa.Column("country", sa.String(length=2), server_default=sa.text("'IN'"), nullable=False),
    )


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("hr_users", "country")
