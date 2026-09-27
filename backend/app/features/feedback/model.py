"""What people tell us: a report that something went wrong, a rating, or a
message from the contact page."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Index, SmallInteger, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, allowed_values


class FeedbackKind(StrEnum):
    """REPORT is an HR saying something the product did is wrong, RATING the
    faces asked for at a milestone, CONTACT the public form, anybody at all."""

    REPORT = "REPORT"
    RATING = "RATING"
    CONTACT = "CONTACT"


class FeedbackTopic(StrEnum):
    """What it is about: the places a model's answer can be wrong, and the
    reasons somebody writes in."""

    # The requirements read out of a job description.
    JOB_EXTRACTION = "JOB_EXTRACTION"
    # A candidate's details read out of a CV.
    CV_EXTRACTION = "CV_EXTRACTION"
    # The match, the verdict and the reasons for it.
    CV_SCREENING = "CV_SCREENING"
    PRESCREEN_QUESTIONS = "PRESCREEN_QUESTIONS"
    # The voice interview's result, as the HR reads it.
    INTERVIEW = "INTERVIEW"
    # The call itself, from the candidate on the link's page.
    INTERVIEW_CALL = "INTERVIEW_CALL"
    GENERAL = "GENERAL"
    COMPLAINT = "COMPLAINT"
    PRIVACY = "PRIVACY"
    BILLING = "BILLING"
    # The milestone rating.
    EXPERIENCE = "EXPERIENCE"


class Feedback(Base):
    """One thing somebody told us, kept whether or not the email to the inbox
    went.

    **Personal data**: a message is somebody's own words and can quote a CV,
    and a contact carries the name and address it was sent from. Nothing here
    reaches a log. It goes with the HR's account.

    Not `Owned`: a contact has no account behind it, so `hr_user_id` is
    nullable, and nothing an HR reads is built from this table.
    """

    __tablename__ = "feedback"
    __table_args__ = (
        allowed_values("kind", FeedbackKind),
        allowed_values("topic", FeedbackTopic),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
        # Whether an HR has already answered a milestone's rating, and the
        # foreign key, so deleting an account does not scan this table.
        Index("ix_feedback_hr_user_id_kind", "hr_user_id", "kind"),
    )

    # `bigint` identity, like `audit_logs`: nothing points at a row here.
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)

    hr_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("hr_users.id", ondelete="CASCADE"))
    kind: Mapped[str]
    topic: Mapped[str]

    # The opening, the application or the interview it is about. No foreign
    # key: it points at one of three tables, and a report is worth keeping
    # after the candidate it is about has been erased.
    subject_id: Mapped[UUID | None]

    # One of the reasons offered as a button, so a report does not need typing.
    reason: Mapped[str | None]
    message: Mapped[str | None]

    # 1 to 5, the faces. Null on a RATING is a milestone the HR dismissed,
    # which is an answer too: they are not asked about it again.
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    # How many CVs the rating was asked at.
    milestone: Mapped[int | None]

    # From the contact form, where there is no account to reply to.
    contact_name: Mapped[str | None]
    contact_email: Mapped[str | None]

    # The screen it was sent from, the path without its query.
    page: Mapped[str | None]

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
