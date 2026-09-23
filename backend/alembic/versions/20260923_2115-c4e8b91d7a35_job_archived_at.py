"""jobs.archived_at

When the HR put this opening away, or null while it is in their list.

**A soft delete, because a hard one is not available here.** `applications.job_id`
is `ON DELETE RESTRICT` precisely so that removing an opening cannot destroy
every CV sent to it from one statement, and that guard is worth keeping. So
"delete this job" is recorded as a timestamp: the row, its candidates, their
screenings and the files all stay exactly where they are, the opening leaves the
list, and `POST /jobs/{id}/restore` puts it back.

**A timestamp, not a boolean.** Both say whether it is archived; only one says
when, which is the question anybody asking about an opening that vanished is
actually asking. It costs the same eight bytes.

**No index.** The list narrows by `hr_user_id` first, which `Owned` already
indexes, and one HR's openings are tens of rows — an index on this column would
be paid for by every write to `jobs` to save nothing measurable on the read. A
partial index belongs with a query slow enough to measure it against.

Additive with no default, so an instance of the previous release keeps working:
it neither reads nor writes the column, and its inserts stay valid — they simply
leave a null, which is "not archived" and is the truth about every row that
exists today. Adding a nullable column with no volatile default is metadata-only,
so the `ACCESS EXCLUSIVE` lock on `jobs` is held for microseconds and nothing is
rewritten.

Revision ID: c4e8b91d7a35
Revises: a1c7d3e9f204
Create Date: 2026-09-23 21:15:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c4e8b91d7a35"
down_revision: str | Sequence[str] | None = "a1c7d3e9f204"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # An `ALTER TABLE` that waits for its lock queues *every* later query on
    # `jobs` behind it, so failing fast and being retried beats a pile-up.
    # `LOCAL`, so it lasts only for this migration's transaction.
    op.execute("SET LOCAL lock_timeout = '5s'")

    op.add_column("jobs", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Drops the column, which un-archives every archived opening.

    Reversible as schema, not as data: nothing is destroyed — the openings and
    their candidates are all still there — but which ones the HR had put away is
    forgotten, and they come back into the list.
    """
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("jobs", "archived_at")
