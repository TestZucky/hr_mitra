"""Every query and write against `sessions`. The ORM does not leave this file.

**The one repository that takes a session rather than a `Scope`**, and the
exception is the reason `Scope` can exist at all: these queries run *before*
anyone is authenticated, so there is no caller to scope them to. Finding the
row for a token is what produces the `hr_user_id` every other read is then
filtered by.

That is safe here, and only here, because the lookup key is 256 bits of secret
that nothing but the holder of the token can supply, it is the authentication,
not a query that forgot its owner.
"""

from datetime import datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import CursorResult, select, update
from sqlalchemy import delete as sql_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.sessions.model import Session


async def get_by_token_hash(db: AsyncSession, token_hash: bytes) -> Session | None:
    """The session a token belongs to, live or not.

    Whether it is still usable is the service's to decide: a repository that
    filtered out expired rows would be holding a business rule, and the caller
    could not tell "no such token" from "your session ran out".
    """
    return (await db.scalars(select(Session).where(Session.token_hash == token_hash))).first()


async def insert(
    db: AsyncSession,
    *,
    hr_user_id: UUID,
    token_hash: bytes,
    expires_at: datetime,
    second_factor: bool,
) -> Session:
    session = Session(
        hr_user_id=hr_user_id,
        token_hash=token_hash,
        expires_at=expires_at,
        second_factor=second_factor,
    )
    db.add(session)
    await db.flush()
    return session


async def revoke(db: AsyncSession, token_hash: bytes, revoked_at: datetime) -> None:
    """One statement, no read first, and nothing to say about a token it does
    not find. `revoked_at IS NULL` keeps the first revocation's time rather
    than moving it every time sign-out is clicked again.
    """
    await db.execute(
        update(Session)
        .where(Session.token_hash == token_hash, Session.revoked_at.is_(None))
        .values(revoked_at=revoked_at)
    )


async def revoke_all_for(
    db: AsyncSession, hr_user_id: UUID, revoked_at: datetime, *, keep: bytes | None = None
) -> None:
    """End every live session of this HR, except the one hashed as `keep`."""
    condition = [Session.hr_user_id == hr_user_id, Session.revoked_at.is_(None)]
    if keep is not None:
        condition.append(Session.token_hash != keep)
    await db.execute(update(Session).where(*condition).values(revoked_at=revoked_at))


async def delete_expired(db: AsyncSession, now: datetime) -> int:
    """Remove every session that has already run out, and say how many.

    **The only thing that bounds this table.** It grows by one row per sign-in
    and nothing else has ever removed one (T06.1b), so without this it is the
    one table in the product that only gets bigger. `ix_sessions_expires_at`
    was created for this sweep and has had no other reader since.

    Expired rows are already useless, `identify_caller` refuses them, so this
    signs nobody out who was still signed in. A row revoked by signing out is
    gone at that moment and never reaches here.

    Not scoped to an HR, unlike everything in this file that follows a token:
    retention is a fact about the system rather than an action on behalf of a
    caller, which is why it runs on the worker and is reachable from no request.
    """
    removed = await db.execute(sql_delete(Session).where(Session.expires_at <= now))
    # `execute` is declared to return `Result`, and a DELETE really returns a
    # `CursorResult`, the only one of the two that knows how many rows it
    # touched. The cast is the narrowing SQLAlchemy's own overloads do not do.
    return cast("CursorResult[Any]", removed).rowcount
