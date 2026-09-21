"""job pay band and details

What an HR types in beside the description: department, location, the pay band,
experience and notice period. The frontend has collected all six since T01; the
table had nowhere to put them.

**Every column is nullable, and that is the point.** The jobs that exist now
were created without these fields, so they genuinely have no answer — a default
would stamp every historic row with a value that may not be true for it. The
API requires them on the way in (T08.1b), so new rows are complete; tightening
to `NOT NULL` is a later change, once every row has been filled in.

Additive, so an instance of the previous release keeps working: it neither
writes these columns nor reads them, and its inserts still satisfy the check
below, which is unknown rather than false when either side is null.

The `ALTER TABLE` takes `ACCESS EXCLUSIVE` on `jobs`, briefly. Adding a column
without a volatile default is metadata-only, and the check scans a table whose
new columns are entirely null — there is nothing in it that can fail. On a
table the size this one will ever be, that is microseconds; it is called out
because the same statement on a large hot table would not be.

Revision ID: a28f5e074756
Revises: 9c87ce9f75b7
Create Date: 2026-09-21 18:40:25.071614

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a28f5e074756"
down_revision: str | Sequence[str] | None = "9c87ce9f75b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("department", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("location", sa.Text(), nullable=True))
    # Lakhs per annum, named on the column so nobody has to guess whether 18
    # means rupees or lakhs. `numeric`, never a float: money does not round the
    # way a float does. 5 digits with 2 decimals reaches 999.99 LPA.
    op.add_column(
        "jobs", sa.Column("salary_min_lpa", sa.Numeric(precision=5, scale=2), nullable=True)
    )
    op.add_column(
        "jobs", sa.Column("salary_max_lpa", sa.Numeric(precision=5, scale=2), nullable=True)
    )
    op.add_column("jobs", sa.Column("experience", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("notice_period", sa.Text(), nullable=True))

    # **Written by hand: autogenerate does not detect a new CheckConstraint in
    # `__table_args__`, and silently produced a migration without it.** A pay
    # band that runs backwards is a typo, and the database is the one place
    # that catches it for every writer — the API, a fix-up script, an importer.
    op.create_check_constraint("salary_range", "jobs", "salary_max_lpa >= salary_min_lpa")


def downgrade() -> None:
    """Drops the six columns and the check, losing whatever was in them.

    Reversible as schema, not as data: `upgrade()` brings the columns back
    empty. On an environment holding real openings that is a restore from
    backup, not this.
    """
    # `op.f()` marks the name as final. Without it the naming convention is
    # applied a second time and the downgrade looks for
    # `ck_jobs_ck_jobs_salary_range`, which does not exist.
    op.drop_constraint(op.f("ck_jobs_salary_range"), "jobs", type_="check")
    op.drop_column("jobs", "notice_period")
    op.drop_column("jobs", "experience")
    op.drop_column("jobs", "salary_max_lpa")
    op.drop_column("jobs", "salary_min_lpa")
    op.drop_column("jobs", "location")
    op.drop_column("jobs", "department")
