"""cv_storage_uri becomes nullable

Retention (T30.1) removes the CV file and leaves the row, so after a purge
there *is* no object — and a `cv_storage_uri` still naming one would be a lie
the download endpoint acts on, minting a signed link to a file that is gone.
Null is the honest value, and it is also the marker that says this row has
already been purged, which is what makes the sweep safe to run again without
re-doing work it has finished.

**Metadata only.** Dropping `NOT NULL` updates the catalog and does not touch
a page, so it takes an `ACCESS EXCLUSIVE` lock for the instant it takes to
write the row in `pg_attribute` — no scan, no rewrite, whatever the table
holds.

**Safe for a rolling deploy in the direction that matters.** An instance of the
previous release reads and writes `cv_storage_uri` exactly as before: it never
writes a null, and it will not meet one until the purge that this migration
precedes has run, which is a release later. The reverse is the constrained
direction — `downgrade()` cannot restore `NOT NULL` once a purge has written
nulls, so it refuses rather than failing halfway. That is the expand half of
expand/contract, and the contract half is never coming: null is the permanent
representation of "the file has been deleted".

Revision ID: a1c7d3e9f204
Revises: 9eef359b0f8a
Create Date: 2026-09-23 05:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c7d3e9f204"
down_revision: str | Sequence[str] | None = "9eef359b0f8a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("applications", "cv_storage_uri", existing_type=sa.Text(), nullable=True)


def downgrade() -> None:
    """Refuses while any row has been purged, rather than failing on the scan.

    `SET NOT NULL` would be rejected by PostgreSQL anyway once a null exists;
    checking first turns that into a sentence saying why, and says the thing
    worth knowing — those nulls are deleted CVs, and there is nothing to put
    back.
    """
    purged = (
        op.get_bind()
        .execute(sa.text("SELECT count(*) FROM applications WHERE cv_storage_uri IS NULL"))
        .scalar_one()
    )
    if purged:
        raise RuntimeError(
            f"{purged} applications have had their CV purged (T30.1). Their "
            "cv_storage_uri is null because the file is gone, so NOT NULL cannot be "
            "restored without inventing data. Downgrade the code, not the schema."
        )
    op.alter_column("applications", "cv_storage_uri", existing_type=sa.Text(), nullable=False)
