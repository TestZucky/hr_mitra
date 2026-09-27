"""Account lockout, end to end.

The per-address limit is looser than this: ten guesses at any accounts, where
this is five at one. These also pin down the three things lockout is easy to
get wrong: it must not say that it happened, it must not be a way to keep a
real HR out for good, and it must lock out **the address doing the guessing**,
never the account from everywhere.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http import HTTPStatus

import pytest
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.http import FORWARDED_FOR
from app.core.redis import create_redis_client
from app.features.auth.lockout import MAX_FAILURES
from app.features.auth.resource import SESSION_COOKIE
from tests.database import (
    PHRASE,
    TEST_REDIS_URL,
    committing_api,
    prepare_test_database,
    register_hr,
)

EMAIL = "asha@northwind.test"
ATTACKER = "198.51.100.66"
HR = "203.0.113.10"


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


@asynccontextmanager
async def _registered() -> AsyncIterator[tuple[AsyncClient, Redis]]:
    """An account, committed, not just flushed: the requests run on a different
    connection and would otherwise see no account at all, and then 401 for the
    wrong reason, which is a test that passes while proving nothing."""
    async with committing_api(behind_proxy=True) as (client, db):
        await _register(db)
        redis = create_redis_client(TEST_REDIS_URL)
        try:
            yield client, redis
        finally:
            await redis.aclose()


async def _register(db: AsyncSession) -> None:
    await register_hr(db, EMAIL, PHRASE)
    await db.commit()


async def _login(client: AsyncClient, password: str, ip: str = ATTACKER) -> Response:
    return await client.post(
        "/auth/login", json={"email": EMAIL, "password": password}, headers={FORWARDED_FOR: ip}
    )


async def _locks(redis: Redis) -> list[str]:
    return sorted(await redis.keys("login:locked:*"))


def test_enough_wrong_passwords_lock_that_address_out() -> None:
    async def check() -> None:
        async with _registered() as (client, redis):
            for _ in range(MAX_FAILURES):
                assert (await _login(client, "wrong")).status_code == HTTPStatus.UNAUTHORIZED

            [lock] = await _locks(redis)
            assert lock.endswith(f":ip:{ATTACKER}")
            assert await redis.ttl(lock) > 0

    asyncio.run(check())


def test_a_locked_address_is_refused_the_right_password() -> None:
    """Otherwise the lock is decoration."""

    async def check() -> None:
        async with _registered() as (client, _):
            for _ in range(MAX_FAILURES):
                await _login(client, "wrong")

            response = await _login(client, PHRASE)

            assert response.status_code == HTTPStatus.UNAUTHORIZED
            assert SESSION_COOKIE not in client.cookies

    asyncio.run(check())


def test_a_stranger_guessing_does_not_keep_the_hr_out() -> None:
    """**The denial of service a per-account lock was.** Five wrong passwords
    from anywhere used to lock the account for everybody, and could be sent
    again every fifteen minutes, for ever. The lock is the stranger's alone."""

    async def check() -> None:
        async with _registered() as (client, _):
            for _ in range(MAX_FAILURES):
                await _login(client, "wrong", ATTACKER)

            assert (await _login(client, PHRASE, HR)).status_code == HTTPStatus.NO_CONTENT
            assert (await _login(client, PHRASE, ATTACKER)).status_code == (HTTPStatus.UNAUTHORIZED)

    asyncio.run(check())


def test_a_locked_account_is_refused_in_exactly_the_same_words() -> None:
    """The enumeration hole lockout opens if it announces itself: lock an
    address deliberately, read off whether it has an account. So the answer is
    the one a wrong password gets, on an address that has no account at all."""

    async def check() -> None:
        async with _registered() as (client, _):
            for _ in range(MAX_FAILURES):
                await _login(client, "wrong")

            locked = (await _login(client, PHRASE)).json()
            unknown = (
                await client.post(
                    "/auth/login",
                    json={"email": "nobody@northwind.test", "password": PHRASE},
                    headers={FORWARDED_FOR: ATTACKER},
                )
            ).json()

            del locked["traceId"], unknown["traceId"]
            assert locked == unknown

    asyncio.run(check())


def test_guessing_at_a_locked_account_does_not_extend_the_lock() -> None:
    """If every further guess pushed the lock out, the guesser could keep it
    shut indefinitely."""

    async def check() -> None:
        async with _registered() as (client, redis):
            for _ in range(MAX_FAILURES):
                await _login(client, "wrong")
            [lock] = await _locks(redis)
            await redis.expire(lock, 60)  # as if most of it had passed

            for _ in range(MAX_FAILURES * 2):
                await _login(client, "wrong")

            assert await redis.ttl(lock) <= 60

    asyncio.run(check())


def test_the_last_attempt_before_the_limit_still_signs_in() -> None:
    """Four mistakes and then the right password is an ordinary Tuesday."""

    async def check() -> None:
        async with _registered() as (client, redis):
            for _ in range(MAX_FAILURES - 1):
                await _login(client, "wrong")

            assert (await _login(client, PHRASE)).status_code == HTTPStatus.NO_CONTENT
            assert await _locks(redis) == []

    asyncio.run(check())


def test_signing_in_forgets_the_earlier_mistakes() -> None:
    """Otherwise mistyping four times over a fortnight, with successful
    sign-ins in between, still ends in a lock."""

    async def check() -> None:
        async with _registered() as (client, redis):
            for _ in range(MAX_FAILURES - 1):
                await _login(client, "wrong")
            await _login(client, PHRASE)

            for _ in range(MAX_FAILURES - 1):
                await _login(client, "wrong")

            assert await _locks(redis) == []

    asyncio.run(check())


def test_a_lock_that_has_run_out_lets_the_address_back_in() -> None:
    """A lock is a delay, not a door that stays shut until support opens it."""

    async def check() -> None:
        async with _registered() as (client, redis):
            for _ in range(MAX_FAILURES):
                await _login(client, "wrong")

            # Waiting out fifteen minutes is not a test.
            await redis.delete(*await _locks(redis))

            assert (await _login(client, PHRASE)).status_code == HTTPStatus.NO_CONTENT

    asyncio.run(check())


def test_a_burst_of_wrong_passwords_locks_once() -> None:
    """Counted and locked in one step, so wrong passwords sent together cannot
    each find the count under the limit, and the trail gets one lock, not
    several."""

    async def check() -> None:
        async with _registered() as (client, redis):
            await asyncio.gather(*(_login(client, "wrong") for _ in range(MAX_FAILURES)))

            assert len(await _locks(redis)) == 1
            assert (await _login(client, PHRASE)).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())
