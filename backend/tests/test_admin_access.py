"""Who may read `/admin`, and what reading it leaves behind (T41.1, D19).

The owner is an address on `OWNER_EMAILS`, not a kind of account. Everybody
else, signed in or not, must get exactly what an unknown path gets, so that
`/admin` cannot even be confirmed to exist. `require_owner` guards nothing yet
(T41.2 adds the first endpoint), so these mount a probe behind it.
"""

import asyncio
from collections.abc import Sequence
from http import HTTPStatus

import pytest
from fastapi import APIRouter, Depends
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.admin.routes import require_owner
from app.features.admin.service import ADMIN_VIEWED
from app.features.audit_logs.model import AuditLog
from app.features.auth.resource import SESSION_COOKIE
from app.features.auth.routes import identify_caller
from app.features.sessions import service as sessions
from tests.database import PHRASE, Inbox, api, prepare_test_database, register_hr, sign_in

OWNER = "asha@northwind.test"
HR = "raj@bluepeak.test"

# Wired the way `app/main.py` wires the real router: the caller first, then the owner check.
probe = APIRouter(prefix="/admin", dependencies=[Depends(identify_caller), Depends(require_owner)])


@probe.get("/probe")
async def _probe() -> dict[str, bool]:
    return {"ok": True}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in(client: AsyncClient, db: AsyncSession, email: str, inbox: Inbox) -> None:
    await register_hr(db, email, PHRASE)
    await sign_in(client, inbox, email)


async def _admin_reads(db: AsyncSession) -> Sequence[AuditLog]:
    return (await db.scalars(select(AuditLog).where(AuditLog.action == ADMIN_VIEWED))).all()


def test_an_owner_is_let_in_and_the_read_is_recorded() -> None:
    async def check() -> None:
        # Signed up in another case than the list spells: the list is typed by
        # hand, and an address is the same address in any case.
        inbox = Inbox()
        async with api(mailer=inbox, owner_emails=frozenset({OWNER}), routers=[probe]) as (
            client,
            db,
        ):
            await _sign_in(client, db, OWNER.upper(), inbox)

            response = await client.get("/admin/probe")

            assert response.status_code == HTTPStatus.OK
            [read] = await _admin_reads(db)
            assert read.hr_user_id is not None

    asyncio.run(check())


@pytest.mark.parametrize(
    ("owners", "email"),
    [
        (frozenset({OWNER}), HR),
        # Empty is nobody, never everybody.
        (frozenset(), OWNER),
        (frozenset({OWNER}), None),
    ],
    ids=["an HR not on the list", "no owner configured", "signed out"],
)
def test_anybody_else_gets_what_an_unknown_path_gets(
    owners: frozenset[str], email: str | None
) -> None:
    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, owner_emails=owners, routers=[probe]) as (client, db):
            if email is not None:
                await _sign_in(client, db, email, inbox)

            refused = await client.get("/admin/probe")
            unknown = await client.get("/no-such-page")

            assert refused.status_code == HTTPStatus.NOT_FOUND
            # All but the path asked for and the request's own trace id.
            differ = {"instance": None, "traceId": None}
            assert {**refused.json(), **differ} == {**unknown.json(), **differ}
            assert await _admin_reads(db) == []

    asyncio.run(check())


def test_an_owner_session_opened_without_the_code_gets_what_an_unknown_path_gets() -> None:
    """**The address is not enough; the session must have come through the
    emailed code** (D22). A session opened on the password alone, before the
    address was on the list, say, reads as nobody's."""

    async def check() -> None:
        async with api(owner_emails=frozenset({OWNER}), routers=[probe]) as (client, db):
            owner = await register_hr(db, OWNER, PHRASE)
            client.cookies.set(SESSION_COOKIE, await sessions.start(db, owner))

            refused = await client.get("/admin/probe")
            unknown = await client.get("/no-such-page")

            assert refused.status_code == HTTPStatus.NOT_FOUND
            differ = {"instance": None, "traceId": None}
            assert {**refused.json(), **differ} == {**unknown.json(), **differ}
            assert await _admin_reads(db) == []

            client.cookies.set(SESSION_COOKIE, await sessions.start(db, owner, second_factor=True))
            assert (await client.get("/admin/probe")).status_code == HTTPStatus.OK

    asyncio.run(check())


@pytest.mark.parametrize(("owners", "expected"), [(frozenset({OWNER}), True), (frozenset(), False)])
def test_auth_me_says_whether_the_caller_is_an_owner(
    owners: frozenset[str], expected: bool
) -> None:
    """What the app decides whether to show the link from, only a hint, as
    `/admin` checks for itself."""

    async def check() -> None:
        inbox = Inbox()
        async with api(mailer=inbox, owner_emails=owners) as (client, db):
            await _sign_in(client, db, OWNER, inbox)

            response = await client.get("/auth/me")

            assert response.json()["isOwner"] is expected

    asyncio.run(check())
