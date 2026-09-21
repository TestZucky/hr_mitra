"""What other features are allowed to ask about an HR.

Thin on purpose: `hr_users` owns the account, and the rules about signing in
belong to `auth`. What this adds is the boundary — `auth` gets the two fields a
login needs, not the ORM row, so a column here is not a thing another feature
can come to depend on.
"""

from typing import NamedTuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.hr_users import repository


class Credentials(NamedTuple):
    """What it takes to check a password, and nothing else.

    `password_hash` is `None` for an HR who has only ever signed in through an
    identity provider (D4). That is not a login failure to report differently —
    it is simply a password that will never match.
    """

    hr_user_id: UUID
    password_hash: str | None


async def credentials_for(db: AsyncSession, email: str) -> Credentials | None:
    """`None` when nobody has that address. The caller must not let that show:
    see `auth.service.sign_in`, which does the same work either way.
    """
    hr_user = await repository.get_by_email(db, email)
    if hr_user is None:
        return None
    return Credentials(hr_user.id, hr_user.password_hash)


class Profile(NamedTuple):
    """What an HR may be told about themselves. Not the row: `password_hash`
    and `locked_until` are ours, and would be published by any DTO built from
    the model rather than from this.
    """

    name: str
    email: str
    company_name: str | None


async def profile_for(db: AsyncSession, hr_user_id: UUID) -> Profile | None:
    """`None` when the account has gone. Sessions cascade with it, so a caller
    in this state should not exist — but a deleted account must read as signed
    out rather than as a crash.
    """
    hr_user = await repository.get_by_id(db, hr_user_id)
    if hr_user is None:
        return None
    return Profile(hr_user.name, hr_user.email, hr_user.company_name)
