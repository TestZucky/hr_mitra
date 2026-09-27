"""free plan usage

What each HR has used of the free plan: CVs uploaded, openings created, and AI
phone screens sent. **Counters that only go up**, where the allowance used to
be counted from the rows themselves. Erasing a candidate deletes their rows,
and with them the count, so upload, erase and upload again was an unlimited
free plan. Nothing that deletes a row touches these.

Additive: three integer columns with a constant default, which PostgreSQL adds
without rewriting the table, so the previous release runs against this schema
unchanged. The backfill counts what is there now, which is the best that can be
known of the past (what was erased is gone). `downgrade()` drops the columns.

Revision ID: c3a9e5d17b20
Revises: 46461078c415
Create Date: 2026-09-27 23:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c3a9e5d17b20"
down_revision: str | Sequence[str] | None = "46461078c415"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = ("cvs_used", "jobs_used", "ai_calls_used")


def upgrade() -> None:
    # Adding a column takes a brief exclusive lock on `hr_users`, which every
    # request reads. Fail fast and be retried rather than queue sign-ins.
    op.execute("SET LOCAL lock_timeout = '5s'")
    for column in _COLUMNS:
        op.add_column(
            "hr_users",
            sa.Column(column, sa.Integer(), server_default=sa.text("0"), nullable=False),
        )
    # A few rows per HR, a handful of HRs: one statement is fine.
    op.execute(
        """
        UPDATE hr_users SET
            cvs_used = (SELECT count(*) FROM applications a WHERE a.hr_user_id = hr_users.id),
            jobs_used = (SELECT count(*) FROM jobs j WHERE j.hr_user_id = hr_users.id),
            ai_calls_used = (
                SELECT count(*) FROM interviews i
                WHERE i.hr_user_id = hr_users.id AND i.status <> 'CANCELLED'
            )
        """
    )


def downgrade() -> None:
    """Drops the counters; the previous release counts rows again."""
    for column in reversed(_COLUMNS):
        op.drop_column("hr_users", column)
