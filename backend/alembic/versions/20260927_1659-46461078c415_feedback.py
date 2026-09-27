"""feedback

What people tell us: a report that something the product did is wrong (a
job's requirements, a CV's details, a screening, the pre-screen questions, an
interview's result), the faces asked for at a milestone, and messages from the
contact page. Emailed to `FEEDBACK_INBOX` as well, where one is set.

**Personal data**: a message is somebody's own words, and a contact keeps the
name and address it came from. Rows go with the HR's account.

Purely additive, a new table nothing reads yet, so the previous release runs
against this schema unchanged, and `downgrade()` drops exactly what
`upgrade()` created. The table is empty while its constraints are built.

Revision ID: 46461078c415
Revises: b8e4d1f7a2c3
Create Date: 2026-09-27 16:59:01.413820

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "46461078c415"
down_revision: str | Sequence[str] | None = "b8e4d1f7a2c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The foreign key takes a momentary lock on `hr_users`. Fail fast and be
    # retried rather than queue every sign-in behind this migration.
    op.execute("SET LOCAL lock_timeout = '5s'")

    op.create_table(
        "feedback",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("hr_user_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("rating", sa.SmallInteger(), nullable=True),
        sa.Column("milestone", sa.Integer(), nullable=True),
        sa.Column("contact_name", sa.Text(), nullable=True),
        sa.Column("contact_email", sa.Text(), nullable=True),
        sa.Column("page", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('REPORT', 'RATING', 'CONTACT')", name=op.f("ck_feedback_kind_set")
        ),
        sa.CheckConstraint(
            "topic IN ('JOB_EXTRACTION', 'CV_EXTRACTION', 'CV_SCREENING', 'PRESCREEN_QUESTIONS',"
            " 'INTERVIEW', 'INTERVIEW_CALL', 'GENERAL', 'COMPLAINT', 'PRIVACY', 'BILLING',"
            " 'EXPERIENCE')",
            name=op.f("ck_feedback_topic_set"),
        ),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name=op.f("ck_feedback_rating_range")),
        sa.ForeignKeyConstraint(
            ["hr_user_id"],
            ["hr_users.id"],
            name=op.f("fk_feedback_hr_user_id_hr_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_feedback")),
    )
    # Whether a milestone's rating is answered, and the foreign key, so deleting
    # an account does not scan this table.
    op.create_index("ix_feedback_hr_user_id_kind", "feedback", ["hr_user_id", "kind"], unique=False)


def downgrade() -> None:
    """Drops the table and everything anybody reported in it."""
    op.drop_index("ix_feedback_hr_user_id_kind", table_name="feedback")
    op.drop_table("feedback")
