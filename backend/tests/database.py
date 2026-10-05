"""A real PostgreSQL for the tests that need one, and the two-HR fixture.

Everything else in this suite fakes the session, which is enough to show what
statement gets built. Ownership is the one thing that has to be proved against
the database itself: the question is not what the query says, it is what
PostgreSQL hands back when one HR asks for another's row.

These run against `hr_mitra_test` on the compose stack, never the dev
database, which someone is using by hand, and everything they write is rolled
back, so each test starts from an empty database and no two of them can
interfere.

Reusing this for another resource is `async with two_hrs() as (mine, theirs):`
and then whatever rows that resource needs, created through the two scopes.
"""

import asyncio
import os
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from alembic.config import Config
from fastapi import APIRouter
from httpx import ASGITransport, AsyncClient, Response
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import make_url, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from alembic import command
from app.core.config import AppEnv, Settings
from app.core.db import Base
from app.core.llm import LlmClient
from app.core.mailer import Mailer
from app.core.ownership import Scope
from app.core.redis import create_redis_client
from app.core.storage import InMemoryObjectStore, ObjectStore
from app.core.turnstile import HumanCheck
from app.core.voice import VoiceClient
from app.features.hr_users import repository as hr_users
from app.features.hr_users.passwords import hash_password
from app.features.interviews.listener import CallListeners
from app.main import create_app

# The password every test in this suite signs in with.
#
# One copy, here, rather than nine identical literals: it has to satisfy
# `PASSWORD_RULES`, and a rule added there must not mean finding every test
# file that happens to spell a password out. Named PHRASE rather than for what
# it is, ruff reads the obvious name as a credential left in the source.
PHRASE = "Correct-Horse-Battery-Staple-9"


# The compose stack publishes PostgreSQL on 15432, with the local-only
# credentials from `.env.example`. A database of its own, not the dev one: a
# test must not be able to touch data someone is looking at, and a rollback is
# not a good enough promise to bet that on.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://hr_mitra:local-dev-only@127.0.0.1:15432/hr_mitra_test",
)

# Logical database 1 on the same Redis, never 0, that is the one dev uses,
# and these tests empty whatever they are pointed at.
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:16379/1")

ALEMBIC_DIRECTORY = Path(__file__).resolve().parent.parent / "alembic"

_prepared = False


def prepare_test_database() -> None:
    """Create the database if it is missing, bring it to head, once per session.

    **Skips** rather than fails when PostgreSQL is not there: `make up` is not a
    prerequisite of `make test` for the rest of the suite, and a developer
    running one unrelated test should not need the stack. CI has to run with the
    stack up, so that the skip is never how this suite passes (T27).
    """
    global _prepared
    if _prepared:
        return

    try:
        asyncio.run(_create_database_if_missing())
    except (OSError, SQLAlchemyError) as exc:
        url = make_url(TEST_DATABASE_URL).render_as_string(hide_password=True)
        pytest.skip(f"no PostgreSQL for {url}, run `make up` first ({exc})")

    _migrate()
    _prepared = True


async def _create_database_if_missing() -> None:
    url = make_url(TEST_DATABASE_URL)
    # `CREATE DATABASE` cannot run inside a transaction, hence AUTOCOMMIT, and
    # it has to be issued from some other database on the same server.
    engine = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            exists = await connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
            )
            if not exists:
                # An identifier cannot be a bind parameter. The value is ours,
                # out of TEST_DATABASE_URL, not anything a test supplies.
                await connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        await engine.dispose()


def _migrate() -> None:
    """The real migrations rather than `create_all()`: what these tests run
    against should be the schema that gets deployed, constraints and all.

    Configured in code rather than from `alembic.ini`, because `env.py` calls
    `fileConfig()` on the ini and that would reconfigure logging for the rest of
    the suite. `alembic/env.py` reads `DATABASE_URL` through `Settings`, so it
    is set for the call and put back, every other test needs the URL that
    nothing dials.
    """
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIRECTORY))

    previous = os.environ["DATABASE_URL"]
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    try:
        command.upgrade(config, "head")
    finally:
        os.environ["DATABASE_URL"] = previous


def _settings() -> Settings:
    """Everything else comes from the environment `conftest.py` set up."""
    return Settings(app_env=AppEnv.TEST, database_url=TEST_DATABASE_URL, redis_url=TEST_REDIS_URL)


@asynccontextmanager
async def transaction() -> AsyncIterator[AsyncSession]:
    """A session on a transaction that is always rolled back.

    Nothing a test writes survives it, so the database stays empty, the tests
    do not have to agree on an order, and a fixed email address cannot collide
    with the next test's.
    """
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        async with engine.connect() as connection:
            began = await connection.begin()
            db = AsyncSession(bind=connection, expire_on_commit=False)
            try:
                yield db
            finally:
                await db.close()
                # Always a rollback, never a commit: the point of the fixture.
                await began.rollback()
    finally:
        await engine.dispose()


@asynccontextmanager
async def two_hrs() -> AsyncIterator[tuple[Scope, Scope]]:
    """Two HRs who have never heard of each other, as `(mine, theirs)`."""
    async with transaction() as db:
        yield (
            Scope(db, await register_hr(db, "mine@northwind.test")),
            Scope(db, await register_hr(db, "theirs@bluepeak.test")),
        )


async def register_hr(
    db: AsyncSession, email: str, password: str | None = None, *, verified: bool = True
) -> UUID:
    """An HR to hang rows off, for a test that needs the session itself rather
    than a scope, the sessions feature, which runs before a caller exists.

    With a `password`, one that can sign in.

    **Confirmed by default**, because signing in is refused until the address
    is (T06.4c) and almost every test here is about something further along
    than that. `verified=False` is for the ones that are about the rule itself.
    """
    hr_user = await hr_users.insert(
        db,
        name="Demo HR",
        email=email,
        company_name="Demo Company",
        password_hash=hash_password(password) if password else None,
    )
    if verified:
        hr_user.email_verified_at = datetime.now(UTC)
        await db.flush()
    return hr_user.id


class Inbox:
    """A mailer that keeps the codes it sends, for a test that has to type
    them, a confirmation code (D4) or an owner's sign-in code (D22)."""

    def __init__(self) -> None:
        self.verification_codes: list[str] = []
        self.sign_in_codes: list[str] = []
        self.reset_codes: list[str] = []
        # Who was told their password changed, as (to, by a reset code).
        self.password_changes: list[tuple[str, bool]] = []
        # Who was welcomed after confirming, as (to, name, link).
        self.welcomes: list[tuple[str, str, str]] = []
        # The interview's two (D21): the links sent to candidates, and the
        # results sent to HRs, as (to, result).
        self.interview_links: list[str] = []
        self.interview_results: list[tuple[str, str]] = []
        # And what each said, as (summary, facts, good signs, to check).
        self.interview_result_bodies: list[tuple[str, list[str], list[str], list[str]]] = []
        # What reached the feedback inbox, as (to, subject, text, reply_to).
        self.feedback: list[tuple[str, str, str, str | None]] = []

    async def send_verification_code(self, *, email: str, code: str, minutes: int) -> None:
        self.verification_codes.append(code)

    async def send_sign_in_code(self, *, email: str, code: str, minutes: int) -> None:
        self.sign_in_codes.append(code)

    async def send_password_reset_code(self, *, email: str, code: str, minutes: int) -> None:
        self.reset_codes.append(code)

    async def send_password_changed(self, *, email: str, name: str, link: str, reset: bool) -> None:
        self.password_changes.append((email, reset))

    async def send_welcome(
        self,
        *,
        email: str,
        name: str,
        link: str,
        cvs: int,
        openings: int,
        phone_screens: int,
    ) -> None:
        self.welcomes.append((email, name, link))

    async def send_interview_invite(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        company: str | None,
        link: str,
        expires_on: str,
        minutes: int,
    ) -> None:
        self.interview_links.append(link)

    async def send_interview_result(
        self,
        *,
        email: str,
        candidate_name: str,
        job_title: str,
        result: str,
        summary: str,
        facts: list[str],
        good_signs: list[str],
        to_check: list[str],
        link: str,
    ) -> None:
        self.interview_results.append((email, result))
        self.interview_result_bodies.append((summary, facts, good_signs, to_check))

    async def send_feedback(
        self, *, inbox: str, subject: str, text: str, reply_to: str | None
    ) -> None:
        self.feedback.append((inbox, subject, text, reply_to))


async def sign_in(client: AsyncClient, inbox: Inbox, email: str) -> None:
    """Sign in as anybody: an HR is in after the password, an owner (D22) after
    the emailed code as well, which this reads out of `inbox`."""
    started = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    if started.status_code == HTTPStatus.NO_CONTENT:
        return
    assert started.status_code == HTTPStatus.ACCEPTED, started.text
    finished = await client.post(
        "/auth/login/code",
        json={"challengeId": started.json()["challengeId"], "code": inbox.sign_in_codes[-1]},
    )
    assert finished.status_code == HTTPStatus.NO_CONTENT, finished.text


@asynccontextmanager
async def api(
    *,
    owner_emails: frozenset[str] = frozenset(),
    routers: Sequence[APIRouter] = (),
    mailer: Mailer | None = None,
    feedback_inbox: str | None = None,
    new_device_code: bool = False,
) -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
    """The real application, over a transaction that is rolled back.

    A contract test has to go through everything a deployed request goes
    through, routing, validation, the middleware, the error handlers, so this
    drives the app built by `create_app`, not the services underneath it.

    What makes that safe to run repeatedly is the session factory: every
    request gets a session bound to **one** connection whose transaction is
    discarded at the end. `join_transaction_mode="create_savepoint"` is the
    part that matters, the request boundary always commits, and this turns
    that into releasing a savepoint, so a successful request still leaves
    nothing behind.

    Yields the client and a session on that same connection, for arranging the
    rows a test needs. Same connection means the same transaction, so a row
    flushed there is visible to the requests that follow.

    `https://` because the session cookie is `Secure`: over `http` the client
    would silently refuse to keep it, and every test here would fail for a
    reason that has nothing to do with the code.

    Pass `owner_emails` to name an owner (D19), and `routers` to mount routes
    only a test needs, a probe behind a dependency that guards nothing yet.
    Pass `mailer`, an `Inbox`, to read what was sent, such as an owner's
    sign-in code, and `feedback_inbox` to have reports emailed to it. Pass
    `new_device_code` to ask every HR for a code on a browser not remembered.
    """
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        async with engine.connect() as connection:
            began = await connection.begin()

            def session_factory() -> AsyncSession:
                return AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )

            app = create_app(
                _settings().model_copy(
                    update={
                        "owner_emails": owner_emails,
                        "feedback_inbox": feedback_inbox,
                        "new_device_code": new_device_code,
                    }
                )
            )
            for router in routers:
                app.include_router(router)
            if mailer is not None:
                app.state.mailer = mailer
            app.state.db_session_factory = session_factory
            redis = await emptied_redis()
            await app.state.redis.aclose()
            app.state.redis = redis

            arranging = session_factory()
            try:
                async with AsyncClient(
                    transport=ASGITransport(app=app), base_url="https://testserver"
                ) as client:
                    yield client, arranging
            finally:
                await arranging.close()
                await began.rollback()
                await redis.aclose()
                # `create_app` builds a pool of its own that nothing here uses,
                # and no lifespan runs to dispose it.
                await app.state.db_engine.dispose()
    finally:
        await engine.dispose()


async def emptied_redis() -> Redis:
    """A client on the test database, emptied first.

    Rate-limit counters outlive a request by design, so unlike the SQL side
    there is no transaction to roll back, the way one test stops affecting the
    next is that each starts from nothing.
    """
    client = create_redis_client(TEST_REDIS_URL)
    try:
        await client.flushdb()
    except (OSError, RedisError) as exc:
        pytest.skip(f"no Redis at {TEST_REDIS_URL}, run `make up` first ({exc})")
    return client


async def a_minute_passes() -> None:
    """Ends every address's wait between two codes, for a test about what
    happens after it rather than about the wait itself."""
    client = create_redis_client(TEST_REDIS_URL)
    try:
        keys = [key async for key in client.scan_iter("auth:code-cooldown:*")]
        if keys:
            await client.delete(*keys)
    finally:
        await client.aclose()


@asynccontextmanager
async def committing_api(
    *,
    object_store: ObjectStore | None = None,
    mailer: Mailer | None = None,
    llm: LlmClient | None = None,
    voice: VoiceClient | None = None,
    human_check: HumanCheck | None = None,
    behind_proxy: bool = False,
) -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
    """`api()`, but the writes are real, and the tables are emptied afterwards.

    For the few things that are *about* a write outliving the request that made
    it, a failed sign-in is recorded while the login is being refused, so it is
    written in a session of its own and committed. The rolled-back harness cannot show that
    working: everything there shares one connection, so the second session
    nests inside the first one's savepoint and the request's rollback discards
    it. Bound to separate connections, which is what production does, it
    survives, and that is the behaviour worth a test.

    The price is that these tests really commit, so they clean up after
    themselves rather than being undone. Emptied from the metadata rather than
    a list of names, so a table added later is included without anyone
    remembering.

    Pass `mailer` for the same reason in the other direction: the default one
    always succeeds, so a test about what a *failed* send costs has to hand in
    one that fails. Pass `llm`, a scripted fake, for an endpoint that asks
    the model in the request.

    The object store is always the fake, never the one `create_app` built, so
    nothing here reaches the emulator, `test_storage.py` is the only module that
    should depend on it being up. Pass `object_store` and keep the reference when
    the test needs to read back what the request stored.

    Pass `behind_proxy` to trust the test client as a proxy, so a request can
    say which address it comes from with `X-Real-IP`, for what is counted per
    address.
    """
    engine = create_async_engine(TEST_DATABASE_URL)
    try:
        app = create_app(
            Settings(
                app_env=AppEnv.TEST,
                database_url=TEST_DATABASE_URL,
                redis_url=TEST_REDIS_URL,
                trusted_proxy_cidrs=["127.0.0.1/32"] if behind_proxy else [],
            )
        )
        app.state.db_session_factory = async_sessionmaker(engine, expire_on_commit=False)
        redis = await emptied_redis()
        await app.state.redis.aclose()
        app.state.redis = redis
        app.state.object_store = object_store or InMemoryObjectStore()
        if mailer is not None:
            app.state.mailer = mailer
        if llm is not None:
            app.state.llm = llm
        if voice is not None:
            app.state.voice = voice
        if human_check is not None:
            app.state.human_check = human_check
        # Built on whatever voice client and sessions the test left in place.
        app.state.call_listeners = CallListeners(app.state.voice, app.state.db_session_factory)

        async with (
            AsyncClient(transport=ASGITransport(app=app), base_url="https://testserver") as client,
            app.state.db_session_factory() as db,
        ):
            try:
                yield client, db
            finally:
                await app.state.call_listeners.close()
                await db.rollback()
                await db.execute(
                    text(f"TRUNCATE {', '.join(Base.metadata.tables)} RESTART IDENTITY CASCADE")
                )
                await db.commit()
                await redis.aclose()
                await app.state.db_engine.dispose()
    finally:
        await engine.dispose()


async def post_open_job(client: AsyncClient, body: dict[str, Any]) -> Response:
    """`POST /jobs`, then publish it, an opening takes CVs only once it is OPEN
    (T36). Returns the creation response, so a caller reads the id as before."""
    created = await client.post("/jobs", json=body)
    assert created.status_code == HTTPStatus.CREATED
    published = await client.patch(f"/jobs/{created.json()['id']}", json={"status": "OPEN"})
    assert published.status_code == HTTPStatus.OK
    return created
