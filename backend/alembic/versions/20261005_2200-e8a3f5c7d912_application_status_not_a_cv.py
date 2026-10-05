"""applications.status may be NOT_A_CV

A file uploaded as a CV that turns out to be something else, a job description
or an offer letter (2026-10-05). It is never screened, its CV is given back,
and it is left out of every list and count unless asked for by name.

**NOT VALID, then VALIDATE**, as `a6c2e9f14d07` did: `applications` grows with
every CV, so the constraint is swapped under a short lock and checked under one
that lets reads and writes carry on.

**Safe for a rolling deploy.** The new constraint only admits more; an instance
of the previous release never writes NOT_A_CV.

Revision ID: e8a3f5c7d912
Revises: c4d9e1a7b356
Create Date: 2026-10-05 22:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e8a3f5c7d912"
down_revision: str | Sequence[str] | None = "c4d9e1a7b356"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WITH = (
    "status IN ('UPLOADED', 'PROCESSING', 'SCREENED', 'FAILED', "
    "'TELEPHONIC_ROUND', 'SHORTLISTED', 'REJECTED', 'NOT_A_CV')"
)
WITHOUT = (
    "status IN ('UPLOADED', 'PROCESSING', 'SCREENED', 'FAILED', "
    "'TELEPHONIC_ROUND', 'SHORTLISTED', 'REJECTED')"
)


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_applications_status_set"), "applications", type_="check")
    op.execute(
        f"ALTER TABLE applications ADD CONSTRAINT ck_applications_status_set CHECK ({WITH}) "
        "NOT VALID"
    )
    op.execute("ALTER TABLE applications VALIDATE CONSTRAINT ck_applications_status_set")


def downgrade() -> None:
    """Refuses while any file is NOT_A_CV, rather than failing on the check:
    the previous schema has nowhere to put one, and turning it into a candidate
    is not a migration's to decide."""
    skipped = (
        op.get_bind()
        .execute(sa.text("SELECT count(*) FROM applications WHERE status = 'NOT_A_CV'"))
        .scalar_one()
    )
    if skipped:
        raise RuntimeError(
            f"{skipped} uploaded files are NOT_A_CV. The previous schema has no such status. "
            "Delete them first, or downgrade the code, not the schema."
        )
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_applications_status_set"), "applications", type_="check")
    op.create_check_constraint(op.f("ck_applications_status_set"), "applications", WITHOUT)
