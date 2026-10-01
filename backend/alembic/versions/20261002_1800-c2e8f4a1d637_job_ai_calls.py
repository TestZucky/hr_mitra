"""jobs.ai_calls_enabled and jobs.ai_call_limit

Whether an opening sends AI phone screens on its own, and how many at most
(2026-10-02). On by default with no limit, which is how every opening has
behaved until now, so existing openings are unchanged.

**Safe for a rolling deploy.** Additive: a boolean with a constant default
(no table rewrite on Postgres 11+) and a nullable column the previous release
never names.

Revision ID: c2e8f4a1d637
Revises: b7c3d9e2f418
Create Date: 2026-10-02 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c2e8f4a1d637"
down_revision: str | Sequence[str] | None = "b7c3d9e2f418"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "jobs",
        sa.Column("ai_calls_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column("jobs", sa.Column("ai_call_limit", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_jobs_ai_call_limit_range"), "jobs", "ai_call_limit BETWEEN 1 AND 1000"
    )


def downgrade() -> None:
    """Forgets each opening's choice; every opening sends AI calls again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_jobs_ai_call_limit_range"), "jobs", type_="check")
    op.drop_column("jobs", "ai_call_limit")
    op.drop_column("jobs", "ai_calls_enabled")
