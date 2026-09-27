"""The session service against a real PostgreSQL: start, check, end.

What these protect is the promise that signing out works. A session that
cannot be revoked server-side is the difference between a stolen laptop being
a problem for ten minutes and being a problem for two weeks.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.sessions import repository, service
from app.features.sessions.model import Session
from tests.database import prepare_test_database, register_hr, transaction


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_a_token_signs_in_as_the_hr_it_was_issued_to() -> None:
    async def check() -> None:
        async with transaction() as db:
            asha = await register_hr(db, "asha@northwind.test")
            rahul = await register_hr(db, "rahul@bluepeak.test")

            asha_token = await service.start(db, asha)
            rahul_token = await service.start(db, rahul)

            assert await service.authenticate(db, asha_token) == service.Caller(asha, False)
            assert await service.authenticate(db, rahul_token) == service.Caller(rahul, False)

    asyncio.run(check())


def test_only_the_hash_of_a_token_is_stored() -> None:
    """The whole point of hashing it: a copy of this table must not let anyone
    sign in as anybody."""

    async def check() -> None:
        async with transaction() as db:
            token = await service.start(db, await register_hr(db, "asha@northwind.test"))

            stored = (await db.scalars(select(Session))).one()
            assert token.encode() not in stored.token_hash
            assert len(stored.token_hash) == 32  # a SHA-256 digest, not the token

    asyncio.run(check())


def test_an_unknown_token_signs_in_as_nobody() -> None:
    async def check() -> None:
        async with transaction() as db:
            await service.start(db, await register_hr(db, "asha@northwind.test"))

            assert await service.authenticate(db, "not-a-real-token") is None

    asyncio.run(check())


def test_a_revoked_session_stops_working() -> None:
    """Signing out, and the reason sessions are rows rather than signed tokens."""

    async def check() -> None:
        async with transaction() as db:
            token = await service.start(db, await register_hr(db, "asha@northwind.test"))
            assert await service.authenticate(db, token) is not None

            await service.revoke(db, token)

            assert await service.authenticate(db, token) is None

    asyncio.run(check())


def test_revoking_twice_keeps_the_first_time_and_does_not_fail() -> None:
    """Sign-out gets clicked twice, and gets called with a token that was never
    real. Neither is an error, and neither rewrites history."""

    async def check() -> None:
        async with transaction() as db:
            token = await service.start(db, await register_hr(db, "asha@northwind.test"))
            await service.revoke(db, token)
            first = await _revoked_at(db)

            await service.revoke(db, token)
            await service.revoke(db, "not-a-real-token")

            assert await _revoked_at(db) == first

    asyncio.run(check())


def test_an_expired_session_stops_working() -> None:
    """Checked against the clock, not just against revocation: a session
    nobody signs out of must still stop working on its own."""

    async def check() -> None:
        async with transaction() as db:
            hr_user_id = await register_hr(db, "asha@northwind.test")
            token = await service.start(db, hr_user_id)
            await _expire(db, at=datetime.now(UTC) - timedelta(seconds=1))

            assert await service.authenticate(db, token) is None

    asyncio.run(check())


def test_a_session_lasts_the_lifetime_it_was_given() -> None:
    """A wrong unit here, seconds for days, would sign everyone out
    constantly or never, and nothing else would notice."""

    async def check() -> None:
        async with transaction() as db:
            before = datetime.now(UTC)
            await service.start(db, await register_hr(db, "asha@northwind.test"))

            stored = (await db.scalars(select(Session))).one()
            assert before + service.SESSION_LIFETIME <= stored.expires_at
            assert stored.expires_at <= datetime.now(UTC) + service.SESSION_LIFETIME

    asyncio.run(check())


def test_a_token_is_not_reused_between_sessions() -> None:
    """Two sign-ins are two sessions: revoking the laptop must not sign the
    phone out as well."""

    async def check() -> None:
        async with transaction() as db:
            hr_user_id = await register_hr(db, "asha@northwind.test")

            laptop = await service.start(db, hr_user_id)
            phone = await service.start(db, hr_user_id)
            assert laptop != phone

            await service.revoke(db, laptop)

            assert await service.authenticate(db, laptop) is None
            assert await service.authenticate(db, phone) == service.Caller(hr_user_id, False)

    asyncio.run(check())


def test_the_repository_reports_a_token_it_has_never_seen() -> None:
    """The unscoped lookup that bootstraps everything else: it has to answer
    `None` rather than raise, because an unknown cookie is an ordinary event."""

    async def check() -> None:
        async with transaction() as db:
            assert await repository.get_by_token_hash(db, b"0" * 32) is None

    asyncio.run(check())


async def _revoked_at(db: AsyncSession) -> datetime | None:
    await db.refresh(session := (await db.scalars(select(Session))).one())
    return session.revoked_at


async def _expire(db: AsyncSession, *, at: datetime) -> None:
    """Age a session by hand. Waiting out a fourteen-day lifetime is not a test."""
    session = (await db.scalars(select(Session))).one()
    session.expires_at = at
    await db.flush()
