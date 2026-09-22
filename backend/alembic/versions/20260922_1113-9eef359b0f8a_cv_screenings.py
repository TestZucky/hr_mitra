"""cv_screenings

The sixth table of `docs/database-schema.md`: one run of the screening engine
over one application — the decision, the evidence behind it, and which model
and prompt produced it.

**Append-only.** A retry inserts a new row and keeps the previous one, so there
is no `updated_at` here: the latest `created_at` for an application is the
decision that stands. Nothing enforces that with a trigger, the same way
nothing does for `audit_logs` — the absence of the column is the rule, and no
code here writes an UPDATE.

Purely additive — a new table nothing was reading a moment ago — so an instance
of the previous release keeps working against this schema unchanged, and
`downgrade()` drops exactly what `upgrade()` created. Nothing here is slow: the
table is empty while its constraints and indexes are built.

**Personal data.** `matched_requirements` quotes the CV as its evidence and
`reason` is written about the candidate. Both are deleted when the application
is (T30), by cascade.

Revision ID: 9eef359b0f8a
Revises: c5a5cb4b2368
Create Date: 2026-09-22 11:13:21.111827

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "9eef359b0f8a"
down_revision: str | Sequence[str] | None = "c5a5cb4b2368"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Creating the table locks nothing that exists, but each foreign key below
    # takes a lock on the table it *points at* — `applications` and `hr_users`.
    # Momentary, so this is for the case where something else is already
    # holding one: fail fast and be retried, rather than queue every later
    # query on those tables behind this migration.
    op.execute("SET LOCAL lock_timeout = '5s'")

    op.create_table(
        "cv_screenings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        # The three lists behind the decision. `[]` rather than null, so
        # "nothing was missing" and "nobody looked" are not the same value to
        # read. A constant default is metadata-only and keeps an insert that
        # does not name them truthful.
        sa.Column(
            "matched_requirements",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "missing_requirements",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "uncertain_requirements",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        # Nullable: a screening the rules in code settled on their own (T17.1)
        # called no model, and naming one would claim something that never ran.
        sa.Column("model_name", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("hr_user_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "decision IN ('PASS', 'REJECT', 'REVIEW')", name=op.f("ck_cv_screenings_decision_set")
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_cv_screenings_application_id_applications"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hr_user_id"],
            ["hr_users.id"],
            name=op.f("fk_cv_screenings_hr_user_id_hr_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cv_screenings")),
    )
    # The only way this table is read: one application's screenings, latest
    # first. It also indexes that foreign key, which leads it, so deleting an
    # application does not scan this whole table.
    op.create_index(
        "ix_cv_screenings_application_id_created_at",
        "cv_screenings",
        ["application_id", "created_at"],
        unique=False,
    )
    # What every scoped query filters on. Not redundant with the index above,
    # which is led by `application_id`.
    op.create_index(
        op.f("ix_cv_screenings_hr_user_id"), "cv_screenings", ["hr_user_id"], unique=False
    )


def downgrade() -> None:
    """Drops the table, and with it every decision ever made about a candidate.

    Reversible as schema, not as data: `upgrade()` brings back an empty table,
    and the applications it described are left looking as though they were
    never screened. On an environment holding real screenings that is a
    restore, not this.
    """
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_index(op.f("ix_cv_screenings_hr_user_id"), table_name="cv_screenings")
    op.drop_index("ix_cv_screenings_application_id_created_at", table_name="cv_screenings")
    op.drop_table("cv_screenings")
