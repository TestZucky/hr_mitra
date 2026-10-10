"""Every query and write against `hr_users`. The ORM does not leave this file."""

from collections.abc import Collection, Sequence
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.countries import INDIA
from app.features.hr_users.email_key import key_of
from app.features.hr_users.model import FreePlanUsage, HrUser


async def get_by_email(session: AsyncSession, email: str) -> HrUser | None:
    """`email` is CITEXT, so the comparison is case-insensitive in the database."""
    return (await session.scalars(select(HrUser).where(HrUser.email == email))).first()


async def insert(
    session: AsyncSession,
    *,
    name: str,
    email: str,
    company_name: str | None = None,
    password_hash: str | None = None,
    country: str = INDIA,
) -> HrUser:
    """`company_name` is filled in at onboarding, after the account exists, and
    `password_hash` is absent for an HR who only ever uses an identity
    provider, so neither is required to create one."""
    hr_user = HrUser(
        name=name,
        email=email,
        email_key=key_of(email),
        company_name=company_name,
        password_hash=password_hash,
        country=country,
    )
    session.add(hr_user)
    # Flush rather than commit: the row gets its id and defaults now, but the
    # caller decides what the whole unit of work is.
    await session.flush()
    return hr_user


async def get_by_id(db: AsyncSession, hr_user_id: UUID) -> HrUser | None:
    """Unscoped by nature: `hr_users` is the tenant, not something a tenant
    owns, and the id has already been established by authentication."""
    return await db.get(HrUser, hr_user_id)


# The only columns an HR may change about themselves. A whitelist rather than
# trust in the schema above it: the write below sets whatever it is handed, and
# this is the one place that can be read to find out what "whatever" may be.
# `email` is the login and `email_verified_at` is evidence, so neither is here.
EDITABLE = frozenset({"name", "company_name"})


async def apply_profile_changes(
    db: AsyncSession, hr_user_id: UUID, changes: dict[str, Any]
) -> HrUser | None:
    """Set the columns named in `changes`, and no others. `None` when the
    account has gone.

    Read-then-write rather than one `UPDATE`, because the caller needs the row
    back: the answer to a profile edit is the profile. Flushed, not committed,
    the request boundary decides the unit of work, so the audit row saying this
    happened commits with it or not at all.
    """
    hr_user = await db.get(HrUser, hr_user_id)
    if hr_user is None:
        return None

    for field, value in changes.items():
        if field not in EDITABLE:
            # Unreachable through the API, whose schema forbids an unknown
            # field and declares only these two. Here so that it stays
            # unreachable when somebody adds a caller that is not the API.
            raise ValueError(f"{field} is not an editable profile field")
        setattr(hr_user, field, value)

    await db.flush()
    return hr_user


async def set_password_hash(db: AsyncSession, hr_user_id: UUID, password_hash: str) -> None:
    """A new password, and any lock lifted with it: the person setting it has
    just proven they read the account's email, which a lock exists to wait for."""
    await db.execute(
        update(HrUser)
        .where(HrUser.id == hr_user_id)
        .values(password_hash=password_hash, locked_until=None)
    )


async def set_email_verified_at(db: AsyncSession, hr_user_id: UUID, at: datetime) -> None:
    """Only when it is not already set, so the timestamp records the first
    confirmation rather than the most recent click."""
    await db.execute(
        update(HrUser)
        .where(HrUser.id == hr_user_id, HrUser.email_verified_at.is_(None))
        .values(email_verified_at=at)
    )


async def signup_counts(db: AsyncSession) -> tuple[int, int, int, int]:
    """Every account, the confirmed ones, and those created in the last 7 and 30
    days, in one pass over the table.

    **Across every HR, for the owner dashboard (T41).** `hr_users` is the
    tenant rather than something a tenant owns, and what comes back is four
    numbers: nothing here belongs to anybody. The windows are measured on the
    database's clock, like every other age in the product.
    """
    row = (
        await db.execute(
            select(
                func.count(),
                func.count(HrUser.email_verified_at),
                func.count().filter(HrUser.created_at >= func.now() - timedelta(days=7)),
                func.count().filter(HrUser.created_at >= func.now() - timedelta(days=30)),
            )
        )
    ).one()
    return row[0], row[1], row[2], row[3]


async def country_counts(db: AsyncSession) -> dict[str, int]:
    """How many accounts are in each country, across every HR, for the owner
    (2026-10-11): numbers per country and no rows."""
    rows = await db.execute(select(HrUser.country, func.count()).group_by(HrUser.country))
    return {str(country): int(count) for country, count in rows.all()}


async def newest_page(db: AsyncSession, *, after: UUID | None, limit: int) -> Sequence[HrUser]:
    """Every HR, newest first, for the owner (T41), never for an HR.

    Keyset on the uuid7 `id`, like every list in the product: it sorts by the
    moment the account was made, so a signup while the owner is paging cannot
    shunt a row onto the next page twice. `after` is the last id seen.
    """
    statement = select(HrUser).order_by(HrUser.id.desc()).limit(limit)
    if after is not None:
        statement = statement.where(HrUser.id < after)
    return (await db.scalars(statement)).all()


async def emails_of(db: AsyncSession, hr_user_ids: Collection[UUID]) -> dict[UUID, str]:
    """Each of these HRs' address, in one query. For the owner (T42)."""
    rows = await db.execute(select(HrUser.id, HrUser.email).where(HrUser.id.in_(hr_user_ids)))
    return {hr_user_id: email for hr_user_id, email in rows.all()}


def _usage_column(usage: str) -> Any:
    return getattr(FreePlanUsage, usage)


def _key_of_account(hr_user_id: UUID) -> Any:
    return select(HrUser.email_key).where(HrUser.id == hr_user_id).scalar_subquery()


async def claim_usage(
    db: AsyncSession, hr_user_id: UUID, usage: str, amount: int, allowance: int
) -> bool:
    """Add `amount` to the person's usage counter if it stays within
    `allowance`, in one statement. **The row lock it takes is the point**: it
    is held to the end of the transaction, so a second claim on the same plan,
    from this account or another address for the same inbox, waits for the
    first to commit and then reads its number, rather than both fitting.

    The row is made on first use, and an account made before has one already,
    which is what carries the numbers across a deleted account."""
    key = await db.scalar(select(HrUser.email_key).where(HrUser.id == hr_user_id))
    if key is None:
        return False
    await db.execute(
        pg_insert(FreePlanUsage)
        .values(email_key=key)
        .on_conflict_do_nothing(index_elements=[FreePlanUsage.email_key])
    )
    column = _usage_column(usage)
    claimed = await db.execute(
        update(FreePlanUsage)
        .where(FreePlanUsage.email_key == key, column + amount <= allowance)
        .values({column: column + amount})
        .returning(FreePlanUsage.email_key)
    )
    return claimed.first() is not None


async def release_usage(db: AsyncSession, hr_user_id: UUID, usage: str, amount: int) -> None:
    """Give back part of a claim that was made and not used. Never below
    nothing: a link sent before these counters existed was never counted."""
    column = _usage_column(usage)
    await db.execute(
        update(FreePlanUsage)
        .where(FreePlanUsage.email_key == _key_of_account(hr_user_id))
        .values({column: func.greatest(column - amount, 0)})
    )


async def usage_of(db: AsyncSession, hr_user_id: UUID, usage: str) -> int:
    used = await db.scalar(
        select(_usage_column(usage)).where(FreePlanUsage.email_key == _key_of_account(hr_user_id))
    )
    return used or 0
