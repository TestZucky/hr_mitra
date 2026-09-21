"""Redis access: the client, and the readiness check that goes with it.

Redis holds the things that are allowed to be lost — rate-limit counters now,
the task queue from T11. Nothing here is a record: anything that has to survive
a restart belongs in PostgreSQL.

It is a readiness dependency all the same: login refuses rather than skipping
its rate limit when this is unreachable (`app/features/auth/rate_limit.py`), so
an instance in that state is better out of rotation than serving errors.
"""

from fastapi import Request
from redis.asyncio import Redis

from app.core.health import ReadinessCheck

# Small, like the database pool: every instance keeps its own, and the counters
# are one round trip each rather than anything long-running.
MAX_CONNECTIONS = 10

# Redis is on the same private network as the API, so a slow reply means
# something is wrong rather than busy. Short, because a login waits on this.
TIMEOUT_SECONDS = 2.0


def create_redis_client(redis_url: str) -> Redis:
    """Build the client. Connects lazily, like the database engine."""
    return Redis.from_url(
        redis_url,
        max_connections=MAX_CONNECTIONS,
        socket_timeout=TIMEOUT_SECONDS,
        socket_connect_timeout=TIMEOUT_SECONDS,
        # Counters come back as integers either way; this keeps anything else
        # read later from being bytes nobody remembered to decode.
        decode_responses=True,
    )


async def redis_client(request: Request) -> Redis:
    """The instance's client.

    One per process, not per request: it is a connection pool already, and the
    calls here are single round trips with no transaction to scope. Depend on
    it with `client: Annotated[Redis, Depends(redis_client)]`.
    """
    client: Redis = request.app.state.redis
    return client


def redis_readiness_check(client: Redis) -> ReadinessCheck:
    """A check for `/health/ready`: can this instance reach Redis at all?"""

    async def check_redis() -> None:
        await client.ping()

    return check_redis
