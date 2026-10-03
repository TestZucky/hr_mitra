from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, Index, SmallInteger, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Owned, TimestampMixin, allowed_values, uuid7


class InterviewStatus(StrEnum):
    """Where one interview link is (D21).

    INVITED until a completed call, **however many attempts that takes**, "not
    a good time", a dropped connection or a closed tab leave it INVITED, and the
    next attempt starts again from the first question. COMPLETED once the
    recording is in; the result follows on the row when it has been scored.
    CANCELLED when a resend replaces it. An expired link is INVITED past its
    `expires_at`, worked out rather than written.
    """

    INVITED = "INVITED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class InterviewResult(StrEnum):
    """What the scoring concluded (D21). PASS shortlists the candidate and
    FAIL rejects them; UNSURE is left for the HR."""

    PASS = "PASS"  # noqa: S105 - a verdict, not a credential
    UNSURE = "UNSURE"
    FAIL = "FAIL"


class HeardState(StrEnum):
    """What the server's own line into the call made of it (D21, 2026-09-28).

    LISTENING while the call is on. HEARD once it ended with the line open
    throughout: `heard` is then what the candidate said, as OpenAI heard it,
    and the interview is scored from it. LOST when the line could not be
    opened or dropped; TAMPERED when the page tried to change the session and
    the server hung up. Neither of those two is ever a pass: without the
    server's own hearing there is nothing but an upload to go on.
    """

    LISTENING = "LISTENING"
    HEARD = "HEARD"
    LOST = "LOST"
    TAMPERED = "TAMPERED"


class Interview(Owned, TimestampMixin, Base):
    """One interview link sent to one candidate, and what came of it.

    **Personal data, and the most sensitive the product holds**: a recording of
    the candidate's voice, what they said, and a judgement of it. Everything
    about the person here goes when the application does, by cascade on
    erasure, and by the retention purge (T30), which also deletes the
    recordings, and never reaches a log.
    """

    __tablename__ = "interviews"
    __table_args__ = (
        allowed_values("status", InterviewStatus),
        allowed_values("result", InterviewResult),
        allowed_values("heard_state", HeardState),
        # At most one live link per candidate: a resend cancels the old one
        # first, and this is what makes two invites racing each other fail
        # rather than leave the candidate two working links.
        # The grant that paid for the call; only the paid ones, as for CVs.
        Index(
            "ix_interviews_call_grant_id",
            "call_grant_id",
            postgresql_where=text("call_grant_id IS NOT NULL"),
        ),
        Index(
            "uq_interviews_live_per_application",
            "application_id",
            unique=True,
            postgresql_where=text("status = 'INVITED'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    application_id: Mapped[UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(server_default=InterviewStatus.INVITED.value)

    # The link's token, hashed: the link is the candidate's only credential, so
    # a copy of this table must not be a way into anybody's interview.
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    # Null when the email did not go (no address, or the provider refused);
    # the candidate page offers a resend.
    email_sent_at: Mapped[datetime | None]

    # The questions, frozen when the link was made, in the order asked. A
    # restart after a call swaps the technical ones for new ones (2026-10-01).
    questions: Mapped[list[str]] = mapped_column(JSONB)
    # The technical questions earlier attempts asked, which a restart's new
    # ones avoid. Null until a link is restarted after a call.
    retired_questions: Mapped[list[str] | None] = mapped_column(JSONB)
    # Each question's points out of 100, aligned with `questions`, as the
    # rubric gave them when the link was made (`script.question_weights`).
    # Null on links made before 2026-10-02: they are scored on the average.
    question_weights: Mapped[list[int] | None] = mapped_column(JSONB)
    # The call's score out of 100 by `question_weights` (2026-10-02), the same
    # number the verdict was decided on. Null until scored, and on a link
    # scored on the plain average.
    score: Mapped[int | None] = mapped_column(SmallInteger)

    # When this link stopped holding the AI phone screen it was paid with
    # (2026-09-29): given back, since nobody started a call on it, or moved to
    # the link that replaced it. Null while it holds it, and for good once a
    # call was started, which spent it.
    allowance_released_at: Mapped[datetime | None]

    # The purchase that paid for this AI phone screen, so a link never used
    # gives it back to that grant and no other. Null when the free plan paid.
    call_grant_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("plan_grants.id", ondelete="RESTRICT")
    )

    attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    consented_at: Mapped[datetime | None]
    started_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]

    # The call as the HR plays it (both voices), and where each question began
    # in it, in milliseconds.
    recording_uri: Mapped[str | None]
    recording_content_type: Mapped[str | None]
    question_marks: Mapped[list[int] | None] = mapped_column(JSONB)
    # The candidate's voice alone, which is what is transcribed, kept only
    # until it has been, then deleted and nulled.
    microphone_uri: Mapped[str | None]

    # Camera photos from the calls, with consent (2026-09-29): `{uri, attempt,
    # takenAt}` each, a few per attempt, so the HR can see who they spoke to.
    # Null or empty when the candidate had no camera or turned it down.
    photos: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)

    # The latest attempt's call, as the server opened it, and what the
    # server's line into it heard: `{question, text, start_ms, end_ms}` per
    # stretch of the candidate's speech, `question` the index asked before it
    # (None before the first). Reset by each start.
    call_id: Mapped[str | None]
    heard: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    heard_state: Mapped[str | None]
    # When the line closed. A line that closed long before the call did (the
    # upload) heard only part of it, which is not a hearing to score from.
    heard_until: Mapped[datetime | None]

    # What the candidate said under each question (server-side transcription,
    # never the browser's), how each answer was assessed, and the result.
    answers: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    summary: Mapped[str | None]
    # The app's own notes on the scored call (2026-10-03), each a sentence,
    # which the summary also begins with: listed apart on the page.
    notes: Mapped[list[str] | None] = mapped_column(JSONB)
    # The model's good signs and things to check before the next round
    # (2026-10-03), each a short phrase. Null on calls scored before.
    highlights: Mapped[list[str] | None] = mapped_column(JSONB)
    follow_ups: Mapped[list[str] | None] = mapped_column(JSONB)
    result: Mapped[str | None]
    scored_at: Mapped[datetime | None]
