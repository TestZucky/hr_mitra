from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, SmallInteger, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Owned, allowed_values, uuid7


class ScreeningDecision(StrEnum):
    """What the engine concluded about one CV.

    Three values rather than two because the honest answer to a thin CV is
    neither yes nor no: `REVIEW` is what the policy returns whenever the
    evidence does not settle it (T17), and rejecting someone confidently on
    thin evidence is the failure this product must not have.
    """

    # ruff reads a constant named PASS as a credential; it is a verdict.
    PASS = "PASS"  # noqa: S105
    REJECT = "REJECT"
    REVIEW = "REVIEW"


class CvScreening(Owned, Base):
    """One run of the screening engine over one application.

    Named `cv_screenings` and not `screenings` because the product has two: this
    one, and the AI screening *call* (E4). A bare `screenings` would not say
    which.

    **Append-only.** A retry inserts a new row and the previous one is kept, so
    the history of what was decided about a candidate, and under which prompt,
    survives a re-run. Nothing updates a row here, which is why there is no
    `updated_at`: the latest `created_at` for an application is the decision
    that stands.

    **Personal data.** `matched_requirements` quotes the CV as its evidence, and
    `reason` is written about the candidate. Both go when the application does
    (T30), by cascade.
    """

    __tablename__ = "cv_screenings"
    __table_args__ = (
        allowed_values("decision", ScreeningDecision),
        CheckConstraint("match_percent BETWEEN 0 AND 100", name="match_percent_range"),
        # The only way this table is read: one application's screenings, latest
        # first. It also indexes the foreign key, which leads it, so deleting
        # an application does not scan this whole table.
        Index("ix_cv_screenings_application_id_created_at", "application_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)

    # CASCADE: a screening is about one application and means nothing without
    # it, so erasing the candidate erases the evidence quoted here too (T30).
    application_id: Mapped[UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))

    decision: Mapped[str]

    # The three lists behind the decision, each item naming a requirement from
    # `jobs.requirements`. A matched item carries the quote from the CV that
    # evidences it; without a quote an item is uncertain, never matched (T17.2).
    # `[]` rather than null, so "nothing was missing" and "nobody looked" are
    # not the same value to read.
    matched_requirements: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    missing_requirements: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    uncertain_requirements: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )

    # The plain-language explanation the HR actually reads. Always written: a
    # decision the person cannot understand is not a decision they can act on.
    reason: Mapped[str]

    # How much of the opening's requirements this run found (T39.1, D17).
    # Arithmetic after the decision, never an input to it. Null for a run that
    # examined no requirements, and for every run before T39.
    match_percent: Mapped[int | None] = mapped_column(SmallInteger)

    # The score part by part, with the weights it was scored with and the
    # flags beside it (2026-10-02, `rubric.breakdown`): `match_percent` is
    # its total. Null for a run with nothing to score and every run before it.
    score_breakdown: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # The share of the must-have skill points this CV earned, 0 to 100: below
    # `scoring.MUST_HAVE_GATE` the bar never passes it (`policy.against_bar`).
    # A column of its own because the lists filter by standing in SQL.
    must_have_percent: Mapped[int | None] = mapped_column(SmallInteger)

    # Which model and which prompt produced this, so a quality change can be
    # traced to what changed (T18). Null when no model was called, the rules
    # in code settled it on their own (T17.1), and naming a model there would
    # claim something that never ran.
    model_name: Mapped[str | None]
    prompt_version: Mapped[str | None]

    # No `updated_at`: a row here is written once and never changed, and the
    # latest one wins. `now()` is the *transaction's* start time, so this
    # orders screenings written in separate transactions, a screening per
    # queued task, a retry per request, which is what the product does. Two
    # written in one transaction would share a value and not be ordered by it.
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
