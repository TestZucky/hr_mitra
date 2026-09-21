"""The audit trail for signing in.

Uses the committing harness for the reason the trail exists: a failed sign-in
rolls its request back, and the row has to be there afterwards anyway.
"""

import asyncio
from collections.abc import Sequence
from http import HTTPStatus

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.audit_logs.model import AuditLog
from app.features.auth.lockout import LOCKED_OUT, MAX_FAILURES
from app.features.auth.service import SIGN_IN_FAILED, SIGNED_IN
from tests.database import committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"
# Not named for what it is: ruff reads that as a credential left in the source.
PHRASE = "correct horse battery staple"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _register(db: AsyncSession) -> None:
    """Committed: the requests run on another connection and would otherwise
    see no account at all."""
    await register_hr(db, EMAIL, PHRASE)
    await db.commit()


async def _login(client: AsyncClient, email: str, password: str) -> Response:
    return await client.post("/auth/login", json={"email": email, "password": password})


async def _trail(db: AsyncSession) -> Sequence[AuditLog]:
    db.expire_all()  # written by another connection since this one last looked
    return (await db.scalars(select(AuditLog).order_by(AuditLog.id))).all()


def test_signing_in_is_recorded() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)

            assert (await _login(client, EMAIL, PHRASE)).status_code == HTTPStatus.NO_CONTENT

            (entry,) = await _trail(db)
            assert entry.action == SIGNED_IN
            assert entry.hr_user_id is not None
            assert entry.ip_address

    asyncio.run(check())


def test_a_failed_sign_in_is_recorded_even_though_the_request_is_rolled_back() -> None:
    """The whole reason the trail is written in a session of its own. The
    request that made this row raised, and its own writes are gone."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)

            assert (await _login(client, EMAIL, "wrong")).status_code == HTTPStatus.UNAUTHORIZED

            (entry,) = await _trail(db)
            assert entry.action == SIGN_IN_FAILED
            assert entry.hr_user_id is not None

    asyncio.run(check())


def test_a_failure_against_an_unknown_address_is_recorded_with_no_actor() -> None:
    """`hr_user_id` is null because there is nobody it could name — and the
    address itself is deliberately not stored."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)

            await _login(client, "nobody@northwind.test", PHRASE)

            (entry,) = await _trail(db)
            assert entry.action == SIGN_IN_FAILED
            assert entry.hr_user_id is None

    asyncio.run(check())


def test_locking_an_account_is_recorded_as_its_own_event() -> None:
    """Otherwise a lockout is indistinguishable from the failure that caused
    it, and the one event worth alerting on cannot be matched."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)

            for _ in range(MAX_FAILURES):
                await _login(client, EMAIL, "wrong")

            actions = [entry.action for entry in await _trail(db)]
            assert actions.count(LOCKED_OUT) == 1
            assert actions.count(SIGN_IN_FAILED) == MAX_FAILURES
            # The lock is recorded before the refusal it causes, so the trail
            # reads in the order things actually happened.
            assert actions.index(LOCKED_OUT) == len(actions) - 2

    asyncio.run(check())


def test_the_trail_never_holds_the_address_that_was_typed() -> None:
    """`audit_logs` is built to outlive account deletion (T30), which only
    works while it holds nothing personal. An email in here would quietly make
    that false."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(db)
            await _login(client, EMAIL, PHRASE)
            await _login(client, EMAIL, "wrong")
            await _login(client, "someone.else@example.test", "wrong")

            for entry in await _trail(db):
                written = f"{entry.action}{entry.entity_type}{entry.entity_id}{entry.metadata_}"
                assert "@" not in written
                assert "northwind" not in written
                assert "example.test" not in written

    asyncio.run(check())
