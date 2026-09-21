"""Every query and write against `hr_users`. The ORM does not leave this file."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.hr_users.model import HrUser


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
) -> HrUser:
    """`company_name` is filled in at onboarding, after the account exists, and
    `password_hash` is absent for an HR who only ever uses an identity
    provider — so neither is required to create one."""
    hr_user = HrUser(name=name, email=email, company_name=company_name, password_hash=password_hash)
    session.add(hr_user)
    # Flush rather than commit: the row gets its id and defaults now, but the
    # caller decides what the whole unit of work is.
    await session.flush()
    return hr_user


async def get_by_id(db: AsyncSession, hr_user_id: UUID) -> HrUser | None:
    """Unscoped by nature: `hr_users` is the tenant, not something a tenant
    owns, and the id has already been established by authentication."""
    return await db.get(HrUser, hr_user_id)


async def set_locked_until(db: AsyncSession, hr_user_id: UUID, until: datetime) -> None:
    """One statement, no read first. `locked_until` is only ever pushed
    further out, never pulled in, so a lock already running is not shortened by
    one that arrives late."""
    await db.execute(
        update(HrUser)
        .where(
            HrUser.id == hr_user_id,
            or_(HrUser.locked_until.is_(None), HrUser.locked_until < until),
        )
        .values(locked_until=until)
    )


async def set_email_verified_at(db: AsyncSession, hr_user_id: UUID, at: datetime) -> None:
    """Only when it is not already set, so the timestamp records the first
    confirmation rather than the most recent click."""
    await db.execute(
        update(HrUser)
        .where(HrUser.id == hr_user_id, HrUser.email_verified_at.is_(None))
        .values(email_verified_at=at)
    )
