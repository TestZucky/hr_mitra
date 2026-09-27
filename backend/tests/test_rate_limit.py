"""The limiter itself: what it counts, and what it does when Redis is gone."""

import asyncio

import pytest
from redis.asyncio import Redis

from app.core.errors import ServiceUnavailableError, TooManyRequestsError
from app.core.rate_limit import give_back
from app.core.redis import create_redis_client
from app.features.auth import rate_limit
from tests.database import emptied_redis

ONE_IP = "198.51.100.7"
ANOTHER_IP = "203.0.113.9"

# Nothing listens on port 1, so a command fails at once rather than waiting out
# the socket timeout.
UNREACHABLE_REDIS = "redis://127.0.0.1:1/0"


async def _fail(client: Redis, ip: str, times: int) -> None:
    for _ in range(times):
        async with rate_limit.guess(client, ip) as guess:
            guess.wrong()


def test_one_address_running_out_does_not_block_another() -> None:
    """Otherwise one attacker takes every customer off the product with them."""

    async def check() -> None:
        client = await emptied_redis()
        try:
            await _fail(client, ONE_IP, rate_limit.MAX_FAILURES)

            with pytest.raises(TooManyRequestsError):
                async with rate_limit.guess(client, ONE_IP):
                    pass
            async with rate_limit.guess(client, ANOTHER_IP):  # unaffected
                pass
        finally:
            await client.aclose()

    asyncio.run(check())


def test_a_right_guess_costs_the_address_nothing() -> None:
    """Failures only: a guess not marked wrong, a password that matched, hands
    its place back, so an office signing in all day never runs out."""

    async def check() -> None:
        client = await emptied_redis()
        try:
            for _ in range(rate_limit.MAX_FAILURES * 2):
                async with rate_limit.guess(client, ONE_IP):
                    pass

            assert await client.get(f"login:failures:{ONE_IP}") == "0"
        finally:
            await client.aclose()

    asyncio.run(check())


def test_a_burst_of_wrong_guesses_is_checked_no_more_than_the_limit() -> None:
    """**The race a check-then-count limiter loses.** Sent together, every
    guess used to find the address under its limit and have its password
    checked. Claimed before the check, no more than `MAX_FAILURES` are.

    Half the allowance is spent first, so the burst stays within the client's
    connection pool and is still twice what is left."""

    left = rate_limit.MAX_FAILURES // 2

    async def check() -> None:
        client = await emptied_redis()
        await _fail(client, ONE_IP, rate_limit.MAX_FAILURES - left)
        checked = 0

        async def one() -> None:
            nonlocal checked
            try:
                async with rate_limit.guess(client, ONE_IP) as guess:
                    checked += 1
                    # A password check takes time; the others arrive meanwhile.
                    await asyncio.sleep(0.01)
                    guess.wrong()
            except TooManyRequestsError:
                pass

        try:
            await asyncio.gather(*(one() for _ in range(left * 2)))

            assert checked == left
        finally:
            await client.aclose()

    asyncio.run(check())


def test_the_window_starts_at_the_first_failure_and_does_not_slide() -> None:
    """A window that moved with every attempt would let someone patient keep
    an address blocked indefinitely, and never let an honest one recover."""

    async def check() -> None:
        client = await emptied_redis()
        try:
            await _fail(client, ONE_IP, 1)
            await client.expire(f"login:failures:{ONE_IP}", 60)  # as if time had passed

            await _fail(client, ONE_IP, 1)

            assert await client.ttl(f"login:failures:{ONE_IP}") <= 60
        finally:
            await client.aclose()

    asyncio.run(check())


def test_the_guard_refuses_when_redis_cannot_be_reached() -> None:
    """Fails closed. An attempt that cannot be counted is exactly the attempt
    this exists to stop, so the answer is 503 rather than a login."""

    async def check() -> None:
        client = create_redis_client(UNREACHABLE_REDIS)
        try:
            with pytest.raises(ServiceUnavailableError):
                async with rate_limit.guess(client, ONE_IP):
                    pass
        finally:
            await client.aclose()

    asyncio.run(check())


def test_a_place_that_cannot_be_given_back_does_not_break_the_response() -> None:
    """The caller already has their answer, a right password. Turning that
    into a 503 would say the counter, not the password, was the problem."""

    async def check() -> None:
        client = create_redis_client(UNREACHABLE_REDIS)
        try:
            await give_back(client, f"login:failures:{ONE_IP}")  # must not raise
        finally:
            await client.aclose()

    asyncio.run(check())
