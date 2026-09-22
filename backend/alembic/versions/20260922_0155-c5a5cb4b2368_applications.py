"""applications

The fifth table of `docs/database-schema.md`, and the first of Epic E2: one
uploaded CV, submitted to one opening. There is no `candidates` table (D8) —
the candidate's details, the stored file and what was parsed out of it are all
columns here, because in V1 they are one-to-one and nothing reads a candidate
across jobs.

Purely additive — a new table nothing was reading a moment ago — so an instance
of the previous release keeps working against this schema unchanged, and
`downgrade()` drops exactly what `upgrade()` created. Nothing here is slow: the
table is empty while its constraints and index are built, and the two foreign
keys have no rows to validate.

**Personal data.** `candidate_name`, `candidate_email`,
`candidate_phone_number`, `cv_parsed_text` and `cv_parsed_data` are the
candidate's own, as is the object `cv_storage_uri` points at. All of it is kept
for as long as the HR keeps the application and is deleted with it (T30), which
takes the screenings and the stored file with them.

Revision ID: c5a5cb4b2368
Revises: 7747b63217d6
Create Date: 2026-09-22 01:55:32.948647

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c5a5cb4b2368"
down_revision: str | Sequence[str] | None = "7747b63217d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Creating the table locks nothing that exists, but each foreign key below
    # takes a lock on the table it *points at* — `hr_users` and `jobs`, both
    # live. The locks are momentary, so this is for the case where something
    # else is already holding one: fail fast and be retried, rather than queue
    # every later query on those tables behind this migration. `LOCAL`, so it
    # lasts only for this migration's transaction.
    op.execute("SET LOCAL lock_timeout = '5s'")

    op.create_table(
        "applications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        # Every row starts here, the moment the file is stored. A constant
        # default is metadata-only, and it means an insert that does not know
        # about this column still writes a truthful row.
        sa.Column("status", sa.Text(), server_default="UPLOADED", nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("candidate_name", sa.Text(), nullable=True),
        sa.Column("candidate_email", postgresql.CITEXT(), nullable=True),
        sa.Column("candidate_phone_number", sa.Text(), nullable=True),
        # The three the upload itself knows, and the only ones that are NOT
        # NULL: everything about the candidate is extracted later (T15, T16),
        # and a default would make a guess indistinguishable from a fact.
        sa.Column("cv_file_name", sa.Text(), nullable=False),
        sa.Column("cv_storage_uri", sa.Text(), nullable=False),
        sa.Column("cv_content_hash", sa.Text(), nullable=False),
        sa.Column("cv_parsed_text", sa.Text(), nullable=True),
        sa.Column("cv_parsed_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("hr_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('UPLOADED', 'PROCESSING', 'SCREENED', 'FAILED', 'SHORTLISTED', 'REJECTED')",
            name=op.f("ck_applications_status_set"),
        ),
        sa.ForeignKeyConstraint(
            ["hr_user_id"],
            ["hr_users.id"],
            name=op.f("fk_applications_hr_user_id_hr_users"),
            ondelete="CASCADE",
        ),
        # RESTRICT on the opening, CASCADE on the owner. Deleting a job would
        # otherwise destroy every CV sent to it from one statement, with no
        # warning; nothing deletes a job today, so refusing is free now and is
        # an error rather than lost candidate data later. Closing an account
        # still removes these rows, through `hr_user_id` above.
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_applications_job_id_jobs"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_applications")),
        # The same file uploaded to the same opening twice is one application —
        # reported as a duplicate by T14, not screened again. A constraint
        # rather than a check-then-insert in code, because two uploads of one
        # batch race. Its index is a btree led by `job_id`, so it also answers
        # "this opening's applications" and the foreign key needs no index of
        # its own.
        sa.UniqueConstraint(
            "job_id", "cv_content_hash", name=op.f("uq_applications_job_id_cv_content_hash")
        ),
    )
    # What every scoped query filters on, and what keeps deleting an HR from
    # scanning this whole table.
    op.create_index(
        op.f("ix_applications_hr_user_id"), "applications", ["hr_user_id"], unique=False
    )


def downgrade() -> None:
    """Drops the table, and with it every uploaded CV's row.

    Reversible as schema, not as data: `upgrade()` brings back an empty table
    and the CVs already in the bucket are then unreferenced. On an environment
    holding real applications that is a restore, not this.
    """
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_index(op.f("ix_applications_hr_user_id"), table_name="applications")
    op.drop_table("applications")
