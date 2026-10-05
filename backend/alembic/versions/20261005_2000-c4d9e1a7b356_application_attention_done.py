"""applications.attention_done

The overview pile the HR marked done with a candidate in it (2026-10-05), so
that card stops counting them until they move into another pile.

**Safe for a rolling deploy.** A nullable column with no default is added
without rewriting the table, and the previous release never names it. The
CHECK goes on `NOT VALID` and is validated after, so the scan that proves the
existing rows (all null) holds a lock that lets reads and writes through.

Revision ID: c4d9e1a7b356
Revises: b7e2d94c1a05
Create Date: 2026-10-05 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c4d9e1a7b356"
down_revision: str | Sequence[str] | None = "b7e2d94c1a05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PILES = (
    "'TO_REVIEW', 'INTERVIEW_TO_DECIDE', 'EXPIRED_INTERVIEW', 'NO_AI_CALL', "
    "'SHORTLISTED', 'UNREADABLE'"
)


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("applications", sa.Column("attention_done", sa.String(), nullable=True))
    # By hand: autogenerate does not see a CheckConstraint in `__table_args__`.
    op.execute(
        "ALTER TABLE applications ADD CONSTRAINT ck_applications_attention_done_set "
        f"CHECK (attention_done IN ({PILES})) NOT VALID"
    )
    op.execute("ALTER TABLE applications VALIDATE CONSTRAINT ck_applications_attention_done_set")


def downgrade() -> None:
    """Forgets which cards the HR marked done: they count everyone again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_applications_attention_done_set"), "applications", type_="check")
    op.drop_column("applications", "attention_done")
