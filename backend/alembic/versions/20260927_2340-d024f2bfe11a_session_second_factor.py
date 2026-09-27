"""sessions.second_factor

Whether a session was opened through the emailed code as well as the password
(D22). `/admin` now asks for it, rather than trusting that every session of an
owner's address came that way.

**False for every session that exists today**, which is the truth about most
of them and the safe answer about the rest: an owner signed in before this
release signs in again, with the code, to read `/admin`. Nobody else notices.

Additive, and safe for the previous release while both run: it neither reads
nor writes the column, and its inserts get the default. A constant default is
metadata-only since PostgreSQL 11, so nothing is rewritten and the `ACCESS
EXCLUSIVE` lock on `sessions`, which every authenticated request reads, is held
for microseconds.

Revision ID: d024f2bfe11a
Revises: 46461078c415
Create Date: 2026-09-27 23:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d024f2bfe11a"
down_revision: str | Sequence[str] | None = "46461078c415"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # An `ALTER TABLE` that waits for its lock queues every later query on
    # `sessions` behind it, which is every signed-in request, so failing fast
    # and being retried beats a pile-up. `LOCAL`, so it lasts only for this
    # migration's transaction.
    op.execute("SET LOCAL lock_timeout = '5s'")

    op.add_column(
        "sessions",
        sa.Column("second_factor", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    """Drops the column. Reversible as schema; which sessions came through the
    code is forgotten, and the release this goes back to never asked."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("sessions", "second_factor")
