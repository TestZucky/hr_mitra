"""Every query and write against `hr_users`. The ORM does not leave this file."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.hr_users.model import HrUser


async def get_by_email(session: AsyncSession, email: str) -> HrUser | None:
    """`email` is CITEXT, so the comparison is case-insensitive in the database."""
    return (await session.scalars(select(HrUser).where(HrUser.email == email))).first()


async def insert(session: AsyncSession, *, name: str, email: str, company_name: str) -> HrUser:
    hr_user = HrUser(name=name, email=email, company_name=company_name)
    session.add(hr_user)
    # Flush rather than commit: the row gets its id and defaults now, but the
    # caller decides what the whole unit of work is.
    await session.flush()
    return hr_user
