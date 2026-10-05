"""jobs.salary_min, jobs.salary_max, jobs.salary_period

An opening's pay as the HR typed it (2026-10-05): whole rupees per month or
per year, so a cook is hired at "₹25,000 a month" rather than "3 LPA". The
`salary_*_lpa` columns stay, written in step by the new release, until a later
one drops them. Existing bands are copied over as rupees a year: 18 LPA is
1800000 per YEAR.

**Safe for a rolling deploy.** Additive and nullable; the previous release
never names these columns, so its inserts leave them null, which the checks
allow. An opening the old release makes between this migration and the new
release starting has no period until the migration that drops the old columns
repeats this copy first (it touches only rows still without one). `jobs` is
small.

Revision ID: f3a8c1d5e962
Revises: d8b2f4a61c37
Create Date: 2026-10-05 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f3a8c1d5e962"
down_revision: str | Sequence[str] | None = "d8b2f4a61c37"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("jobs", sa.Column("salary_min", sa.Integer(), nullable=True))
    op.add_column("jobs", sa.Column("salary_max", sa.Integer(), nullable=True))
    op.add_column("jobs", sa.Column("salary_period", sa.String(), nullable=True))
    # By hand: autogenerate does not see a CheckConstraint in `__table_args__`.
    op.create_check_constraint(
        op.f("ck_jobs_salary_period_set"), "jobs", "salary_period IN ('MONTH', 'YEAR')"
    )
    op.create_check_constraint(
        op.f("ck_jobs_salary_band_range"), "jobs", "salary_max >= salary_min"
    )
    op.create_check_constraint(op.f("ck_jobs_salary_min_not_negative"), "jobs", "salary_min >= 0")
    op.execute(
        "UPDATE jobs SET salary_min = round(salary_min_lpa * 100000),"
        " salary_max = round(salary_max_lpa * 100000), salary_period = 'YEAR'"
        " WHERE salary_period IS NULL AND salary_max_lpa IS NOT NULL"
    )


def downgrade() -> None:
    """Forgets the period; the `salary_*_lpa` columns still hold every band."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_jobs_salary_min_not_negative"), "jobs", type_="check")
    op.drop_constraint(op.f("ck_jobs_salary_band_range"), "jobs", type_="check")
    op.drop_constraint(op.f("ck_jobs_salary_period_set"), "jobs", type_="check")
    op.drop_column("jobs", "salary_period")
    op.drop_column("jobs", "salary_max")
    op.drop_column("jobs", "salary_min")
