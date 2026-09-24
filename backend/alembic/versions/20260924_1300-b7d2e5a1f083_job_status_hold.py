"""jobs.status may be HOLD

Recruitment paused (T36): an opening the HR has stopped for now and may resume.
It is its own status rather than a flag because it is a step in the same line
as OPEN and CLOSED — an opening is exactly one of them — and the transitions
between them are the service's to enforce.

**The CHECK is dropped and recreated**, which is why statuses are a CHECK and
not a native enum (`allowed_values`): adding to an enum is an `ALTER TYPE` that
cannot run in a transaction. Recreating it validates every row under the
`ACCESS EXCLUSIVE` lock the drop took. `jobs` holds an HR's openings — tens of
rows each — so that is a scan of a small table, not one worth a `NOT VALID` /
`VALIDATE` pair.

**Safe for a rolling deploy.** The new constraint only admits more; an instance
of the previous release never writes HOLD and never reads one until an HR
pauses an opening through the new release.

Revision ID: b7d2e5a1f083
Revises: e2b6f0a4c917
Create Date: 2026-09-24 13:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b7d2e5a1f083"
down_revision: str | Sequence[str] | None = "e2b6f0a4c917"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_jobs_status_set"), "jobs", type_="check")
    op.create_check_constraint(
        op.f("ck_jobs_status_set"), "jobs", "status IN ('DRAFT', 'OPEN', 'HOLD', 'CLOSED')"
    )


def downgrade() -> None:
    """Refuses while any opening is paused, rather than failing on the check.

    Those are real openings an HR paused; which of the other three they should
    become is theirs to say, not a migration's.
    """
    paused = (
        op.get_bind()
        .execute(sa.text("SELECT count(*) FROM jobs WHERE status = 'HOLD'"))
        .scalar_one()
    )
    if paused:
        raise RuntimeError(
            f"{paused} openings are paused (HOLD, T36). The previous schema has no such "
            "status. Resume or close them first, or downgrade the code, not the schema."
        )
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_jobs_status_set"), "jobs", type_="check")
    op.create_check_constraint(
        op.f("ck_jobs_status_set"), "jobs", "status IN ('DRAFT', 'OPEN', 'CLOSED')"
    )
