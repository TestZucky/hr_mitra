"""Email verification: the token, and the endpoint that spends it."""

import asyncio
import time
from collections.abc import Callable
from datetime import datetime
from http import HTTPStatus
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.audit_logs.model import AuditLog
from app.features.auth import tokens
from app.features.auth.service import VERIFIED
from app.features.hr_users.model import HrUser
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"

# Not named for what they are, for the same reason as above. The first matches
# the one `conftest.py` puts in the environment, so a token minted here is one
# the running app would accept.
SIGNING_KEY = "a-secret-key-for-tests-only-long-enough"
ANOTHER_KEY = "a-different-key-that-is-also-long-enough"
LINKS = tokens.Verification(SIGNING_KEY, "https://app.test")


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _register(client: AsyncClient, db: AsyncSession) -> str:
    """Sign an HR up and rebuild the token from the link the mailer logged —
    from the same parts, so a token that works here is one that arrived."""
    await client.post(
        "/auth/register", json={"name": "Asha Menon", "email": EMAIL, "password": PHRASE}
    )
    db.expire_all()
    hr_user = (await db.scalars(select(HrUser))).one()
    return (
        tokens.Verification(SIGNING_KEY, "https://testserver")
        .link_for(hr_user.id)
        .split("token=")[1]
    )


async def _verified_at(db: AsyncSession) -> datetime | None:
    db.expire_all()
    return (await db.scalars(select(HrUser))).one().email_verified_at


def test_a_token_round_trips_to_the_hr_it_was_issued_for() -> None:
    hr_user_id = UUID(int=1)

    token = tokens.issue(hr_user_id, SIGNING_KEY)

    assert tokens.verify(token, SIGNING_KEY) == hr_user_id


@pytest.mark.parametrize(
    "damage",
    [
        lambda token: token[:-1],
        lambda token: token + "x",
        lambda token: token.replace(".", "", 1),
        lambda token: "",
        # A real payload with the signature swapped for one somebody made up:
        # the case that matters, since it is what forging actually looks like.
        lambda token: f"{token.rsplit('.', 1)[0]}.n0tth3rea1signature",
    ],
    ids=["truncated", "extended", "mangled", "empty", "forged signature"],
)
def test_a_token_that_was_tampered_with_is_refused(damage: Callable[[str], str]) -> None:
    """Every way of being wrong gets the same answer: the holder of a bad token
    has nothing to do with the difference, and telling them helps whoever is
    probing."""
    hr_user_id = UUID(int=2)
    token = tokens.issue(hr_user_id, SIGNING_KEY)

    assert tokens.verify(damage(token), SIGNING_KEY) is None


def test_a_token_signed_with_another_key_is_refused() -> None:
    """Which is what makes rotating the secret invalidate outstanding links."""
    hr_user_id = UUID(int=3)

    token = tokens.issue(hr_user_id, ANOTHER_KEY)

    assert tokens.verify(token, SIGNING_KEY) is None


def test_a_token_stops_working_once_it_has_expired() -> None:
    """A link left in an inbox must not be a way in months later."""
    hr_user_id = UUID(int=4)
    issued_at = int(time.time())

    token = tokens.issue(hr_user_id, SIGNING_KEY, now=issued_at)

    assert tokens.verify(token, SIGNING_KEY, now=issued_at + 60) == hr_user_id
    later = issued_at + tokens.LIFETIME_SECONDS + 1
    assert tokens.verify(token, SIGNING_KEY, now=later) is None


def test_the_link_points_at_the_front_door_and_carries_the_token() -> None:
    hr_user_id = UUID(int=5)

    link = LINKS.link_for(hr_user_id)

    assert link.startswith("https://app.test/verify?token=")
    assert tokens.verify(link.split("token=")[1], SIGNING_KEY) == hr_user_id


def test_the_link_a_signup_produces_verifies_that_account() -> None:
    """End to end: the link built at signup is one the endpoint accepts, which
    is the only way to know the wiring is right rather than merely present."""

    async def check() -> None:
        async with committing_api() as (client, db):
            token = await _register(client, db)
            assert await _verified_at(db) is None

            response = await client.post("/auth/verify", json={"token": token})

            assert response.status_code == HTTPStatus.NO_CONTENT
            assert await _verified_at(db) is not None

    asyncio.run(check())


def test_verifying_twice_keeps_the_first_time_and_is_not_an_error() -> None:
    """A mail client that prefetches links would otherwise turn one click into
    an error, or quietly rewrite when the address was proven."""

    async def check() -> None:
        async with committing_api() as (client, db):
            token = await _register(client, db)
            await client.post("/auth/verify", json={"token": token})
            first = await _verified_at(db)

            again = await client.post("/auth/verify", json={"token": token})

            assert again.status_code == HTTPStatus.NO_CONTENT
            assert await _verified_at(db) == first

    asyncio.run(check())


def test_a_bad_token_is_refused_and_verifies_nothing() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _register(client, db)

            response = await client.post("/auth/verify", json={"token": "not-a-real-token"})

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert response.json()["code"] == "INVALID_TOKEN"
            assert await _verified_at(db) is None

    asyncio.run(check())


def test_verifying_is_recorded_in_the_trail() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            token = await _register(client, db)

            await client.post("/auth/verify", json={"token": token})

            db.expire_all()
            actions = [
                entry.action
                for entry in (await db.scalars(select(AuditLog).order_by(AuditLog.id))).all()
            ]
            assert actions[-1] == VERIFIED

    asyncio.run(check())


def test_a_link_whose_account_has_gone_is_refused_like_any_other_bad_one() -> None:
    """**The signature can be good and the row still be missing.** The token is
    valid for hours and carries an id; the account it names can be deleted
    inside that window — by retention (T30), or by a developer clearing a test
    account. The link is worth nothing either way.

    Checked before anything is written, because the audit row's foreign key
    would otherwise turn a dead link into a 500 — which is what it did.
    """

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await register_hr(db, EMAIL, PHRASE, verified=False)
            token = _token_for(hr_user_id)
            await db.execute(delete(HrUser).where(HrUser.id == hr_user_id))
            await db.commit()

            response = await client.post("/auth/verify", json={"token": token})

            assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            body = response.json()
            assert body["code"] == "INVALID_TOKEN"
            # The same sentence a forged or expired one gets: saying which
            # would be saying whether the account exists.
            assert body["detail"] == "This verification link is invalid or has expired."

    asyncio.run(check())


def _token_for(hr_user_id: UUID) -> str:
    """The token out of a real link, built from the same parts the mailer's is."""
    return (
        tokens.Verification(SIGNING_KEY, "https://testserver")
        .link_for(hr_user_id)
        .split("token=")[1]
    )
