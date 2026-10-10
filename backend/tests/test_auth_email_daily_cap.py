"""The site's daily allowance of auth emails (production readiness, stage 2):
a fuse for whatever gets past Turnstile, so a flood of signups cannot spend
Resend's 100 a day and stop interview links with it.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus

import pytest
from httpx import AsyncClient

from app.features.auth.rate_limit import EMAILS_PAUSED, may_email_today
from tests.database import Inbox, committing_api, emptied_redis, prepare_test_database

PASSWORD = "a-Long-pass-9!"  # noqa: S105 (a test value)


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    prepare_test_database()


@pytest.fixture(autouse=True)
def cap_of_two(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_EMAIL_DAILY_CAP", "2")


async def _sign_up(client: AsyncClient, email: str) -> int:
    body = {"name": "Asha Menon", "email": email, "password": PASSWORD, "country": "IN"}
    return (await client.post("/auth/register", json=body)).status_code


def test_once_the_day_is_used_up_the_forms_say_so_and_send_nothing() -> None:
    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            assert await _sign_up(client, "one@northwind.test") == HTTPStatus.ACCEPTED
            assert await _sign_up(client, "two@northwind.test") == HTTPStatus.ACCEPTED

            refused = await client.post(
                "/auth/register",
                json={
                    "name": "Asha Menon",
                    "email": "three@northwind.test",
                    "password": PASSWORD,
                    "country": "IN",
                },
            )
            # The same answer for an address with no account: the pause is
            # the site's, so it says nothing about who has one.
            reset = await client.post("/auth/password-reset", json={"email": "nobody@x.test"})

        assert len(inbox.verification_codes) == 2
        for response in (refused, reset):
            assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS
            assert response.json()["code"] == EMAILS_PAUSED
            assert 0 < int(response.headers["Retry-After"]) <= 24 * 60 * 60

    asyncio.run(check())


def test_only_emails_that_are_sent_count() -> None:
    """A reset for an address nobody has is refused and sends nothing, so it
    spends nothing."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, _):
            for _ in range(3):
                response = await client.post("/auth/password-reset", json={"email": "no@x.test"})
                assert response.status_code == HTTPStatus.NOT_FOUND
            assert await _sign_up(client, "one@northwind.test") == HTTPStatus.ACCEPTED

        assert len(inbox.verification_codes) == 1

    asyncio.run(check())


def test_two_sends_at_once_cannot_both_take_the_last_place() -> None:
    async def check() -> None:
        redis = await emptied_redis()
        try:
            key = f"auth:emails:day:{datetime.now(UTC).date().isoformat()}"
            await redis.set(key, 1)

            outcomes = await asyncio.gather(may_email_today(redis, 2), may_email_today(redis, 2))

            assert sorted(outcomes) == [False, True]
        finally:
            await redis.aclose()

    asyncio.run(check())


def test_the_days_count_is_kept_with_an_expiry() -> None:
    """Never left in Redis for good; kept past midnight so it is never missing
    mid-day."""

    async def check() -> None:
        redis = await emptied_redis()
        try:
            assert await may_email_today(redis, 2) is True
            key = f"auth:emails:day:{datetime.now(UTC).date().isoformat()}"
            assert 24 * 60 * 60 < await redis.ttl(key) <= 2 * 24 * 60 * 60
        finally:
            await redis.aclose()

    asyncio.run(check())
