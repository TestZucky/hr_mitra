from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import CITEXT, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Owned, TimestampMixin, allowed_values, uuid7


class ApplicationStatus(StrEnum):
    """How far one uploaded CV has got.

    `UPLOADED` the moment the file is stored, `PROCESSING` while the worker has
    it, then `SCREENED` with a decision or `FAILED` with a `failure_reason`.
    `NOT_A_CV` (2026-10-05) is a file that turned out to be something else, a
    job description or an offer letter: never screened, its CV given back, and
    left out of every list and count unless asked for by name.

    After that the candidate's own line (D23): a PASS moves on to
    `TELEPHONIC_ROUND` by itself, a REVIEW when the HR says so; from there the
    HR shortlists them (`SHORTLISTED`, the last step) or
    `REJECTED`. Here and not on the screening because a screening records what
    the model decided, and these record where the person has got to.
    """

    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"
    SCREENED = "SCREENED"
    FAILED = "FAILED"
    TELEPHONIC_ROUND = "TELEPHONIC_ROUND"
    SHORTLISTED = "SHORTLISTED"
    REJECTED = "REJECTED"
    NOT_A_CV = "NOT_A_CV"


class AttentionPile(StrEnum):
    """The overview's piles of candidates waiting on the HR, one card each.
    A candidate is in one at a time, which is why the one the HR marked done
    is a column and not a table."""

    TO_REVIEW = "TO_REVIEW"
    INTERVIEW_TO_DECIDE = "INTERVIEW_TO_DECIDE"
    EXPIRED_INTERVIEW = "EXPIRED_INTERVIEW"
    NO_AI_CALL = "NO_AI_CALL"
    SHORTLISTED = "SHORTLISTED"
    UNREADABLE = "UNREADABLE"


class Application(Owned, TimestampMixin, Base):
    """One CV submitted to one opening, the candidate, the file and what was
    parsed out of it, all on one row.

    There is no `candidates` table (D8): nothing in V1 reads a candidate across
    jobs, so one uploaded file is one candidate is one application, and the
    contact details below are honestly what they are, what *this CV* said,
    rather than a claim about a person the product has identified. Splitting
    `candidates` out later is one `INSERT … SELECT DISTINCT`.

    **Personal data.** `candidate_name`, `candidate_email`,
    `candidate_phone_number`, `cv_parsed_text`, `cv_parsed_data` and the object
    at `cv_storage_uri` are the candidate's own. They are kept for as long as
    the HR keeps the application and are deleted with it (T30), which deletes
    the screenings and the stored file with them.
    """

    __tablename__ = "applications"
    __table_args__ = (
        allowed_values("status", ApplicationStatus),
        allowed_values("attention_done", AttentionPile),
        # The same file sent to the same opening twice is one application. This
        # is what T14 reports a duplicate from, and it is a constraint rather
        # than a check-then-insert because two uploads of one batch race.
        # Scoped to the job, not the HR: the same CV applying to two openings
        # is two applications, and both deserve their own screening.
        UniqueConstraint("job_id", "cv_content_hash"),
        # The grant that paid for the CV, for what one grant has paid for. Only
        # the paid ones: Free's CVs, the null rows, are never looked up by it.
        Index(
            "ix_applications_cv_grant_id",
            "cv_grant_id",
            postgresql_where=text("cv_grant_id IS NOT NULL"),
        ),
        # No other index. `docs/database-schema.md` asks for `candidate_email`
        # to be indexed with `hr_user_id`, for the erasure that deletes a
        # candidate by address (T30), but `Owned` already indexes
        # `hr_user_id`, so that index leads on the same column and narrows an
        # erasure to one HR's own rows, and every extra index is paid for by
        # every CV of every bulk upload (T14). T30 adds the composite when it
        # has the query to measure it against.
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)

    # RESTRICT, not CASCADE: deleting an opening would otherwise destroy every
    # CV sent to it, silently, from one statement. Nothing deletes a job today,
    # status runs forwards only, DRAFT to OPEN to CLOSED, so this costs
    # nothing now and turns the day someone adds a delete into an error rather
    # than into lost candidate data. Closing an account still removes these
    # rows: that runs through `hr_user_id` below, which does cascade.
    #
    # Not separately indexed: the unique constraint above is a btree led by
    # `job_id`, so it already answers "this job's applications" and indexing
    # the column again would only slow every insert down. RESTRICT needs that
    # index too, without one, deleting a job would scan this whole table.
    #
    # **Null for a CV that belongs to no opening** (T35.1): uploaded from the
    # jobs list, it has none until the worker matches it, and keeps none if it
    # matches nothing. The unique constraint above treats nulls as distinct, so
    # it still refuses one file twice for one opening and is silent otherwise.
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="RESTRICT"))

    # The purchase that paid for this CV (`docs/plans-and-credits.md`), so a CV
    # that turns out unreadable goes back to that grant and no other. Null when
    # the free plan paid. RESTRICT: a grant that paid for something is kept.
    cv_grant_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("plan_grants.id", ondelete="RESTRICT")
    )

    status: Mapped[str] = mapped_column(server_default=ApplicationStatus.UPLOADED)
    # What the HR is shown when `status` is FAILED, "the PDF has no text in
    # it", not a stack trace, or NOT_A_CV, what the file was instead. Null at
    # every other status.
    failure_reason: Mapped[str | None]
    # When the HR moved this candidate on against the AI (2026-09-29): a CV the
    # analysis rejected, into the telephonic round, or a call the AI interview
    # failed, to shortlisted. Null for every step the AI agreed with.
    overridden_at: Mapped[datetime | None]
    # The overview pile the HR marked done with this candidate in it
    # (2026-10-05), so that card stops counting them. A pile, not a flag: a
    # candidate who moves on into another pile is waiting on the HR again.
    attention_done: Mapped[str | None]

    # Personal data, and all nullable: they are extracted from the CV (T16),
    # which happens after the upload that creates the row. Null here means not
    # known yet, or not found in the file.
    candidate_name: Mapped[str | None]
    # CITEXT, as `hr_users.email` is: an address is the same address whatever
    # the CV capitalised, and nothing should have to normalise before comparing.
    candidate_email: Mapped[str | None] = mapped_column(CITEXT)
    # E.164, because this is what T22 dials.
    candidate_phone_number: Mapped[str | None]

    # The file. `cv_storage_uri` is the object's *name* within this
    # environment's bucket, never a `gs://` URI, the bucket is configuration,
    # so moving it is not a data migration. `cv_file_name` is what the HR
    # called the file, kept to show them and never used as a path.
    cv_file_name: Mapped[str]
    # **Null once retention has purged the file** (T30.1). There is no object
    # any more, so a name for one would be a lie the download endpoint would
    # act on, and the null is also what tells the sweep this row is done.
    cv_storage_uri: Mapped[str | None]
    # SHA-256 of the file's bytes, hex. Of the bytes rather than the text, so
    # duplicate detection needs nothing to have been parsed yet.
    cv_content_hash: Mapped[str]

    # Personal data, filled in by T15 and T16. `cv_parsed_text` is the whole CV
    # as text and is never selected by a list query; PostgreSQL stores a value
    # that size out of line, so it costs the list nothing to have it here.
    cv_parsed_text: Mapped[str | None]
    cv_parsed_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    # 5 to 10 questions for a first call with this candidate, `{category,
    # text}`, written from the CV and the opening when the HR asks for them.
    # Null until they have been asked for.
    prescreen_questions: Mapped[list[dict[str, str]] | None] = mapped_column(JSONB)
