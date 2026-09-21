"""job description file

Where an uploaded JD lives, and what it was called. `jobs.description` is the
*pasted* job description and stays exactly what it is — a job may have either,
both or neither, and T13 extracts requirements from whichever is there.

**`jd_storage_uri` holds the object's name inside this environment's bucket, not
a full `gs://` URI.** The bucket is configuration (`STORAGE_BUCKET`), so keeping
it out of the column means renaming or moving a bucket does not mean rewriting
every row. The column is named for the convention in `docs/database-schema.md`,
which calls the CV equivalent `cv_storage_uri`; T14 introduces that one and can
settle whether both should say `object_name` instead.

Both nullable, and no default. Every job that exists has no JD file, and there
is nothing truthful to put there — a default would claim each of them points at
an object that was never written.

Additive, so an instance of the previous release keeps working: it neither reads
nor writes these columns, and its inserts stay valid. Adding a column with no
volatile default is metadata-only, so the `ACCESS EXCLUSIVE` lock on `jobs` is
held for microseconds and nothing is rewritten.

Revision ID: 7747b63217d6
Revises: a28f5e074756
Create Date: 2026-09-21 20:59:56.122962

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "7747b63217d6"
down_revision: str | Sequence[str] | None = "a28f5e074756"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # An `ALTER TABLE` that waits for its lock queues *every* later query on
    # `jobs` behind it, so failing fast and being retried beats a pile-up. The
    # statements below are metadata-only and should never wait at all — this is
    # for the case where something else is already holding a lock. `LOCAL`, so it
    # lasts only for this migration's transaction.
    #
    # `database-changes.md` asks for this on every DDL migration. The three
    # before this one do not have it.
    op.execute("SET LOCAL lock_timeout = '5s'")

    op.add_column("jobs", sa.Column("jd_storage_uri", sa.Text(), nullable=True))
    # The name as uploaded, kept to show the HR and to name the download. It is
    # never part of a path: `put()` generates the object's name, precisely so
    # that nothing a caller typed can become one.
    op.add_column("jobs", sa.Column("jd_file_name", sa.Text(), nullable=True))


def downgrade() -> None:
    """Drops both columns, losing which object each job's JD was.

    Reversible as schema, not as data: `upgrade()` brings the columns back empty
    and the objects in the bucket are then unreferenced. On an environment
    holding real openings that is a restore, not this.
    """
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("jobs", "jd_file_name")
    op.drop_column("jobs", "jd_storage_uri")
