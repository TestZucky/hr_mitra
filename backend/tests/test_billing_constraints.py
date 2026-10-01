"""What the billing tables themselves refuse (2026-10-02).

Nothing writes them yet; these are the limits that must hold for every writer
once billing does, above all that a grant can never spend more AI phone
screens than it was given, buffer included, or more CVs than it bought.
"""

import asyncio
from uuid import UUID

import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.billing.model import Payment, PaymentStatus, Plan, PlanGrant
from tests.database import prepare_test_database, transaction


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _grant(db: AsyncSession) -> UUID:
    grant = PlanGrant(
        email_key="k" * 64,
        plan=Plan.PAY_AS_YOU_SCAN,
        cvs=100,
        ai_calls=10,
        ai_call_buffer=2,
    )
    db.add(grant)
    await db.flush()
    return grant.id


def test_a_grant_spends_its_buffer_and_not_one_call_more() -> None:
    async def check() -> None:
        async with transaction() as db:
            grant_id = await _grant(db)
            await db.execute(
                update(PlanGrant).where(PlanGrant.id == grant_id).values(ai_calls_used=12)
            )
            with pytest.raises(IntegrityError, match="ck_plan_grants_ai_calls_used_range"):
                await db.execute(
                    update(PlanGrant).where(PlanGrant.id == grant_id).values(ai_calls_used=13)
                )

    asyncio.run(check())


def test_a_grant_spends_no_more_cvs_than_it_bought() -> None:
    async def check() -> None:
        async with transaction() as db:
            grant_id = await _grant(db)
            with pytest.raises(IntegrityError, match="ck_plan_grants_cvs_used_range"):
                await db.execute(
                    update(PlanGrant).where(PlanGrant.id == grant_id).values(cvs_used=101)
                )

    asyncio.run(check())


def test_a_payment_is_not_paid_without_what_confirmed_it() -> None:
    async def check() -> None:
        async with transaction() as db:
            db.add(
                Payment(
                    email_key="k" * 64,
                    cvs=100,
                    ai_calls=10,
                    estimated_pass_pct=20,
                    amount_paise=39000,
                    status=PaymentStatus.PAID,
                    razorpay_order_id="order_1",
                )
            )
            with pytest.raises(IntegrityError, match="ck_payments_paid_has_payment"):
                await db.flush()

    asyncio.run(check())
