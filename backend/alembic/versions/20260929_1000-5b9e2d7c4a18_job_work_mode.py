"""jobs.work_mode

Where an opening's work is done: ONSITE, HYBRID or REMOTE. Asked on the form
so the interviewer can answer a candidate who asks, rather than the JD's prose
being the only place it is said.

**Nullable**: an opening made before this has no answer for an office role,
and guessing on-site or hybrid for it would put words in the HR's mouth. The
one answer the old rows do carry is backfilled: the form stored a remote role
as the location "Remote", so those become REMOTE.

**Safe for a rolling deploy.** Additive; the previous release never names the
column, so its inserts leave it null, which the CHECK allows. The backfill
touches the few remote rows of a small table.

Revision ID: 5b9e2d7c4a18
Revises: 82e72037432f
Create Date: 2026-09-29 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "5b9e2d7c4a18"
down_revision: str | Sequence[str] | None = "82e72037432f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("jobs", sa.Column("work_mode", sa.String(), nullable=True))
    # By hand: autogenerate does not see a CheckConstraint in `__table_args__`.
    op.create_check_constraint(
        op.f("ck_jobs_work_mode_set"), "jobs", "work_mode IN ('ONSITE', 'HYBRID', 'REMOTE')"
    )
    op.execute("UPDATE jobs SET work_mode = 'REMOTE' WHERE lower(trim(location)) = 'remote'")


def downgrade() -> None:
    """Drops the answer from every opening. A remote one keeps its location
    "Remote"; hybrid and on-site are lost, and would be asked again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_jobs_work_mode_set"), "jobs", type_="check")
    op.drop_column("jobs", "work_mode")
