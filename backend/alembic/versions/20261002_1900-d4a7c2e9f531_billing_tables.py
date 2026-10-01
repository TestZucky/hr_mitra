"""payments, plan_grants, and which grant paid for a CV or a call

The billing schema from `docs/plans-and-credits.md` ("Data") and
`docs/payments-razorpay.md` (2026-10-02): one payment per purchase, one grant
of CVs and AI phone screens per payment, with its own counters, and
`applications.cv_grant_id` / `interviews.call_grant_id` for what each grant
paid for. Tables only: nothing writes them until billing is built.

**Safe for a rolling deploy.** Two new tables and two new nullable columns the
previous release never names. The indexes on the new columns are partial
(`IS NOT NULL`) and the columns are empty, so each index and foreign key
reads only nulls; both tables are small at launch, and `lock_timeout` makes
the migration give up rather than queue behind a long transaction.

Revision ID: d4a7c2e9f531
Revises: c2e8f4a1d637
Create Date: 2026-10-02 19:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d4a7c2e9f531"
down_revision: str | Sequence[str] | None = "c2e8f4a1d637"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column[sa.DateTime]]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hr_user_id", sa.Uuid(), nullable=True),
        sa.Column("email_key", sa.String(length=64), nullable=False),
        sa.Column("cvs", sa.Integer(), nullable=False),
        sa.Column("ai_calls", sa.Integer(), nullable=False),
        sa.Column("estimated_pass_pct", sa.Integer(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), server_default="CREATED", nullable=False),
        sa.Column("razorpay_order_id", sa.Text(), nullable=False),
        sa.Column("razorpay_payment_id", sa.Text(), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invoice_number", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status <> 'PAID' OR (razorpay_payment_id IS NOT NULL AND paid_at IS NOT NULL)",
            name=op.f("ck_payments_paid_has_payment"),
        ),
        sa.CheckConstraint(
            "status IN ('CREATED', 'PAID', 'FAILED', 'REFUNDED')",
            name=op.f("ck_payments_status_set"),
        ),
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_payments_amount_positive")),
        sa.CheckConstraint(
            "cvs >= 0 AND ai_calls >= 0", name=op.f("ck_payments_counts_not_negative")
        ),
        sa.CheckConstraint(
            "estimated_pass_pct BETWEEN 0 AND 100",
            name=op.f("ck_payments_estimated_pass_pct_range"),
        ),
        sa.ForeignKeyConstraint(
            ["hr_user_id"],
            ["hr_users.id"],
            name=op.f("fk_payments_hr_user_id_hr_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
        sa.UniqueConstraint("invoice_number", name=op.f("uq_payments_invoice_number")),
        sa.UniqueConstraint("razorpay_order_id", name=op.f("uq_payments_razorpay_order_id")),
        sa.UniqueConstraint("razorpay_payment_id", name=op.f("uq_payments_razorpay_payment_id")),
    )
    op.create_index(op.f("ix_payments_email_key"), "payments", ["email_key"])
    op.create_index(op.f("ix_payments_hr_user_id"), "payments", ["hr_user_id"])

    op.create_table(
        "plan_grants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email_key", sa.String(length=64), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=True),
        sa.Column("plan", sa.Text(), nullable=False),
        sa.Column("cvs", sa.Integer(), nullable=False),
        sa.Column("ai_calls", sa.Integer(), nullable=False),
        sa.Column("ai_call_buffer", sa.Integer(), nullable=False),
        sa.Column("cvs_used", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("ai_calls_used", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("estimated_pass_pct", sa.Integer(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("plan IN ('PAY_AS_YOU_SCAN')", name=op.f("ck_plan_grants_plan_set")),
        sa.CheckConstraint(
            "ai_calls_used BETWEEN 0 AND ai_calls + ai_call_buffer",
            name=op.f("ck_plan_grants_ai_calls_used_range"),
        ),
        sa.CheckConstraint(
            "cvs >= 0 AND ai_calls >= 0 AND ai_call_buffer >= 0",
            name=op.f("ck_plan_grants_counts_not_negative"),
        ),
        sa.CheckConstraint(
            "cvs_used BETWEEN 0 AND cvs", name=op.f("ck_plan_grants_cvs_used_range")
        ),
        sa.CheckConstraint(
            "estimated_pass_pct BETWEEN 0 AND 100",
            name=op.f("ck_plan_grants_estimated_pass_pct_range"),
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_plan_grants_payment_id_payments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan_grants")),
        sa.UniqueConstraint("payment_id", name=op.f("uq_plan_grants_payment_id")),
    )
    op.create_index(op.f("ix_plan_grants_email_key"), "plan_grants", ["email_key"])

    for table, column in (("applications", "cv_grant_id"), ("interviews", "call_grant_id")):
        op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
        op.create_index(
            f"ix_{table}_{column}",
            table,
            [column],
            postgresql_where=sa.text(f"{column} IS NOT NULL"),
        )
        op.create_foreign_key(
            op.f(f"fk_{table}_{column}_plan_grants"),
            table,
            "plan_grants",
            [column],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    """Drops what was bought. Only safe while nothing has been: there is no
    purchase flow yet, so these are empty."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    for table, column in (("interviews", "call_grant_id"), ("applications", "cv_grant_id")):
        op.drop_constraint(op.f(f"fk_{table}_{column}_plan_grants"), table, type_="foreignkey")
        op.drop_index(f"ix_{table}_{column}", table_name=table)
        op.drop_column(table, column)
    op.drop_index(op.f("ix_plan_grants_email_key"), table_name="plan_grants")
    op.drop_table("plan_grants")
    op.drop_index(op.f("ix_payments_hr_user_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_email_key"), table_name="payments")
    op.drop_table("payments")
