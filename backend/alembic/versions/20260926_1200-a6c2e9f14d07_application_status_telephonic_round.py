"""applications.status may be TELEPHONIC_ROUND

The step between the AI analysis and the physical interview (D22): a PASS
moves into it on its own, a REVIEW when the HR says so, and from it the HR
moves a candidate on to the physical interview (SHORTLISTED) or rejects them.
A status rather than a flag because it is a step in the same line — a
candidate is in exactly one of them — and the transitions are the service's
to enforce.

**NOT VALID, then VALIDATE.** Unlike `jobs`, `applications` grows with every
CV uploaded. Adding the constraint NOT VALID takes the lock only long enough to
swap it; VALIDATE then scans under a lock that lets reads and writes carry on.

**Then every candidate already passing moves on**, as one screened today
would: SCREENED, in an opening, and at or above its bar on their latest
screening without a failed rule (`policy.against_bar`'s PASS). `updated_at`
moves with them, so a page open on the old status is told it is stale rather
than deciding over the move. Only rows whose status is the pipeline's are
touched — nothing a person has decided.

**Safe for a rolling deploy.** The new constraint only admits more; an instance
of the previous release never writes TELEPHONIC_ROUND, and would show one as an
unknown status until it is replaced.

Revision ID: a6c2e9f14d07
Revises: d3aadd0c1a28
Create Date: 2026-09-26 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a6c2e9f14d07"
down_revision: str | Sequence[str] | None = "d3aadd0c1a28"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WITH = (
    "status IN ('UPLOADED', 'PROCESSING', 'SCREENED', 'FAILED', "
    "'TELEPHONIC_ROUND', 'SHORTLISTED', 'REJECTED')"
)
WITHOUT = "status IN ('UPLOADED', 'PROCESSING', 'SCREENED', 'FAILED', 'SHORTLISTED', 'REJECTED')"


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_applications_status_set"), "applications", type_="check")
    op.execute(
        f"ALTER TABLE applications ADD CONSTRAINT ck_applications_status_set CHECK ({WITH}) "
        "NOT VALID"
    )
    op.execute("ALTER TABLE applications VALIDATE CONSTRAINT ck_applications_status_set")
    op.execute(
        """
        UPDATE applications AS a
        SET status = 'TELEPHONIC_ROUND', updated_at = now()
        FROM jobs AS j,
             (SELECT DISTINCT ON (application_id) application_id, decision, match_percent
              FROM cv_screenings
              ORDER BY application_id, created_at DESC) AS s
        WHERE a.status = 'SCREENED'
          AND a.job_id = j.id
          AND s.application_id = a.id
          AND s.decision <> 'REJECT'
          AND s.match_percent >= j.min_match_percent
        """
    )


def downgrade() -> None:
    """Refuses while any candidate is in the telephonic round, rather than
    failing on the check: whether each should go back to SCREENED or on to a
    decision is the HR's to say, not a migration's."""
    in_round = (
        op.get_bind()
        .execute(sa.text("SELECT count(*) FROM applications WHERE status = 'TELEPHONIC_ROUND'"))
        .scalar_one()
    )
    if in_round:
        raise RuntimeError(
            f"{in_round} candidates are in the telephonic round (D22). The previous schema "
            "has no such status. Decide them first, or downgrade the code, not the schema."
        )
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f("ck_applications_status_set"), "applications", type_="check")
    op.create_check_constraint(op.f("ck_applications_status_set"), "applications", WITHOUT)
