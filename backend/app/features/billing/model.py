"""What an HR has bought: one payment, and the grant of CVs and AI phone
screens it gives (`docs/plans-and-credits.md`, "Data").

Tables only, for now: the purchase flow, Razorpay and spending from a grant
come with billing, after the platform is live. Free keeps its counters in
`free_plan_usage`.
"""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, allowed_values, uuid7


class PaymentStatus(StrEnum):
    """Where one payment is. CREATED when the order is made, PAID once the
    server has confirmed it with Razorpay itself, FAILED when it never went
    through. REFUNDED is kept for the refund policy that comes back with the
    payment gateway; nothing is refunded for now."""

    CREATED = "CREATED"
    PAID = "PAID"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


class Plan(StrEnum):
    """What a grant was bought as. Free is not one: it has no grant."""

    PAY_AS_YOU_SCAN = "PAY_AS_YOU_SCAN"


class Payment(TimestampMixin, Base):
    """One purchase, from the order to the money confirmed.

    **Not owned in the `Owned` sense**: `hr_user_id` is set to null when the
    account is deleted, because a payment is a financial record that outlives
    it. `email_key` says whose plan it was, as for free usage.

    The amount is worked out by the server from what was asked for, never sent
    by the browser.
    """

    __tablename__ = "payments"
    __table_args__ = (
        allowed_values("status", PaymentStatus),
        CheckConstraint("cvs >= 0 AND ai_calls >= 0", name="counts_not_negative"),
        CheckConstraint("amount_paise > 0", name="amount_positive"),
        CheckConstraint("estimated_pass_pct BETWEEN 0 AND 100", name="estimated_pass_pct_range"),
        # A payment the server confirmed has what confirmed it.
        CheckConstraint(
            "status <> 'PAID' OR (razorpay_payment_id IS NOT NULL AND paid_at IS NOT NULL)",
            name="paid_has_payment",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    hr_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("hr_users.id", ondelete="SET NULL"), index=True
    )
    email_key: Mapped[str] = mapped_column(String(64), index=True)
    cvs: Mapped[int]
    ai_calls: Mapped[int]
    estimated_pass_pct: Mapped[int]
    amount_paise: Mapped[int]
    status: Mapped[str] = mapped_column(server_default=PaymentStatus.CREATED.value)
    razorpay_order_id: Mapped[str] = mapped_column(unique=True)
    razorpay_payment_id: Mapped[str | None] = mapped_column(unique=True)
    paid_at: Mapped[datetime | None]
    invoice_number: Mapped[str | None] = mapped_column(unique=True)


class PlanGrant(TimestampMixin, Base):
    """The CVs and AI phone screens one purchase gives, with its own counters.

    **Counters, not a row per thing spent**, claimed with a conditional
    `UPDATE` exactly as Free's are, so the check and the spend are one
    statement. `ai_call_buffer` is the free calls on top of the ones bought
    (20%, rounded down); buffer calls used is `max(0, ai_calls_used -
    ai_calls)`. A grant never expires, and is spent oldest first.

    `payment_id` is null for a grant the owner gives by hand (D19).
    """

    __tablename__ = "plan_grants"
    __table_args__ = (
        allowed_values("plan", Plan),
        CheckConstraint(
            "cvs >= 0 AND ai_calls >= 0 AND ai_call_buffer >= 0", name="counts_not_negative"
        ),
        CheckConstraint("cvs_used BETWEEN 0 AND cvs", name="cvs_used_range"),
        CheckConstraint(
            "ai_calls_used BETWEEN 0 AND ai_calls + ai_call_buffer", name="ai_calls_used_range"
        ),
        CheckConstraint("estimated_pass_pct BETWEEN 0 AND 100", name="estimated_pass_pct_range"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    email_key: Mapped[str] = mapped_column(String(64), index=True)
    payment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT"), unique=True
    )
    plan: Mapped[str]
    cvs: Mapped[int]
    ai_calls: Mapped[int]
    ai_call_buffer: Mapped[int]
    cvs_used: Mapped[int] = mapped_column(server_default=text("0"))
    ai_calls_used: Mapped[int] = mapped_column(server_default=text("0"))
    estimated_pass_pct: Mapped[int | None]
