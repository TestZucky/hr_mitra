"""The limiter itself: what it counts, and what it does when Redis is gone."""

import asyncio

import pytest
from redis.asyncio import Redis

from app.core.errors import ServiceUnavailableError, TooManyRequestsError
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
        await rate_limit.record_failure(client, ip)


def test_one_address_running_out_does_not_block_another() -> None:
    """Otherwise one attacker takes every customer off the product with them."""

    async def check() -> None:
        client = await emptied_redis()
        try:
            await _fail(client, ONE_IP, rate_limit.MAX_FAILURES)

            with pytest.raises(TooManyRequestsError):
                await rate_limit.guard(client, ONE_IP)
            await rate_limit.guard(client, ANOTHER_IP)  # unaffected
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
                await rate_limit.guard(client, ONE_IP)
        finally:
            await client.aclose()

    asyncio.run(check())


def test_a_failure_that_cannot_be_counted_does_not_break_the_response() -> None:
    """The caller is already being told their password was wrong. Turning that
    into a 503 would say the counter, not the password, was the problem."""

    async def check() -> None:
        client = create_redis_client(UNREACHABLE_REDIS)
        try:
            await rate_limit.record_failure(client, ONE_IP)  # must not raise
        finally:
            await client.aclose()

    asyncio.run(check())
