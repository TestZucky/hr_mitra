"""A six-digit code under a burst of guesses, against Redis itself.

What the attempt limit is for only holds if it holds for guesses sent all at
once: six digits is a small space, and five tries at it is the whole of what
protects a password reset, a signup and an owner's sign-in.
"""

import asyncio
from datetime import timedelta

from app.features.auth import one_time_code
from app.features.auth.one_time_code import MAX_ATTEMPTS
from tests.database import emptied_redis

KEY = "test:code"
CODE = "123456"
WRONG = "654321"


def test_a_burst_of_wrong_guesses_gets_only_the_allowed_tries() -> None:
    """Read, compared and counted in separate steps, every guess of a burst
    read "no attempts yet" and was compared. Now only `MAX_ATTEMPTS` are, and
    then the code is gone, the right one included."""

    async def check() -> None:
        client = await emptied_redis()
        try:
            await one_time_code.store(client, KEY, CODE, timedelta(minutes=5))

            results = await asyncio.gather(
                *(one_time_code.redeem(client, KEY, WRONG) for _ in range(MAX_ATTEMPTS * 2))
            )

            compared = [stored for stored, _ in results if stored is not None]
            assert len(compared) == MAX_ATTEMPTS
            assert not any(accepted for _, accepted in results)
            assert await client.exists(KEY) == 0
            assert await one_time_code.redeem(client, KEY, CODE) == (None, False)
        finally:
            await client.aclose()

    asyncio.run(check())


def test_the_right_code_is_accepted_once_however_many_send_it() -> None:
    async def check() -> None:
        client = await emptied_redis()
        try:
            await one_time_code.store(client, KEY, CODE, timedelta(minutes=5), challenge="c1")
            await one_time_code.redeem(client, KEY, WRONG)

            results = await asyncio.gather(
                *(one_time_code.redeem(client, KEY, CODE) for _ in range(10))
            )

            accepted = [stored for stored, ok in results if ok]
            assert len(accepted) == 1
            assert accepted[0] is not None
            assert accepted[0]["challenge"] == "c1"
        finally:
            await client.aclose()

    asyncio.run(check())


def test_a_hash_with_no_code_is_no_code_rather_than_a_crash() -> None:
    """What a late wrong guess used to leave behind: its count, landing after
    the delete, made a hash with attempts and nothing else, and no expiry. The
    next redeem read `stored["code"]` and answered 500."""

    async def check() -> None:
        client = await emptied_redis()
        try:
            await client.hset(KEY, mapping={"attempts": "1"})

            assert await one_time_code.redeem(client, KEY, CODE) == (None, False)
            assert await client.exists(KEY) == 0
        finally:
            await client.aclose()

    asyncio.run(check())
