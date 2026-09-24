"""applications.job_id becomes nullable

A CV uploaded from the jobs list arrives without an opening (T35.1): the worker
reads it and matches it to one of the HR's open openings, and until it has,
there is no job to name. One that matches none keeps the null for good — it is
the HR's CV, paid for, and listed as "Didn't match any opening".

**The duplicate rule is unchanged for CVs with an opening.** The unique
constraint on `(job_id, cv_content_hash)` treats nulls as distinct, so it keeps
refusing the same file twice for one opening and says nothing about CVs with
none — the upload checks those itself.

**Metadata only.** Dropping `NOT NULL` updates the catalog and does not touch a
page: an `ACCESS EXCLUSIVE` lock for the instant it takes to write the row in
`pg_attribute`, no scan and no rewrite.

**Safe for a rolling deploy.** An instance of the previous release always
writes a `job_id` and never meets a null until the new endpoint, which ships in
this same release, has written one.

Revision ID: e2b6f0a4c917
Revises: c4e8b91d7a35
Create Date: 2026-09-24 11:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e2b6f0a4c917"
down_revision: str | Sequence[str] | None = "c4e8b91d7a35"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("applications", "job_id", existing_type=sa.Uuid(), nullable=True)


def downgrade() -> None:
    """Refuses while any CV has no opening, rather than failing on the scan.

    Those rows are real CVs that matched nothing, and there is no opening to
    invent for them.
    """
    unmatched = (
        op.get_bind()
        .execute(sa.text("SELECT count(*) FROM applications WHERE job_id IS NULL"))
        .scalar_one()
    )
    if unmatched:
        raise RuntimeError(
            f"{unmatched} applications have no opening (T35.1): they were uploaded from "
            "the jobs list and matched none. NOT NULL cannot be restored without "
            "deleting them or inventing an opening. Downgrade the code, not the schema."
        )
    op.alter_column("applications", "job_id", existing_type=sa.Uuid(), nullable=False)
