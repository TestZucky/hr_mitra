"""What happens to an application when its task fails: retries, and the state
the HR is left looking at when there are none left (T11.2).

Against a real PostgreSQL, because the idempotency mechanism *is* the row's own
status — there is no lock in the application code to test instead. A stream
redelivers a message whose worker died, so a task has to expect to run twice,
and screening a CV twice means paying for a second model call and writing a
second decision nobody asked for.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from taskiq import TaskiqMessage, TaskiqResult

from app.core.ownership import Scope
from app.core.queue import MAX_ATTEMPTS, retry_middleware
from app.features.applications import repository as applications
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.tasks import (
    EXHAUSTED_REASON,
    FailApplicationMiddleware,
    application_labels,
)
from app.features.jobs import repository as jobs
from app.features.jobs.model import JobStatus
from tests.database import prepare_test_database, register_hr, transaction, two_hrs


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_a_redelivered_task_does_not_screen_an_application_twice() -> None:
    """The idempotency rule, and the reason the claim exists at all."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            application = await _an_upload(mine)
            application.status = ApplicationStatus.SCREENED

            assert await applications.claim_for_processing(mine, application.id) is None
            # Still the decision that was reached, not reset by the retry.
            assert application.status == ApplicationStatus.SCREENED

    asyncio.run(check())


def test_a_task_whose_worker_died_can_claim_the_row_again() -> None:
    """PROCESSING is what a killed worker leaves behind. Refusing it would
    strand the CV in a status it never leaves, which is the failure T11.3's
    crash test exists to catch."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            application = await _an_upload(mine)

            first = await applications.claim_for_processing(mine, application.id)
            assert first is not None
            assert first.status == ApplicationStatus.PROCESSING

            assert await applications.claim_for_processing(mine, application.id) is not None

    asyncio.run(check())


def test_an_hr_decision_is_not_undone_by_a_late_task() -> None:
    """SHORTLISTED and REJECTED are the person's own verdict. A task arriving
    late must not drag the row back into PROCESSING underneath them."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            application = await _an_upload(mine)
            application.status = ApplicationStatus.SHORTLISTED

            assert await applications.claim_for_processing(mine, application.id) is None

    asyncio.run(check())


def test_a_claim_clears_the_reason_left_by_an_earlier_failure() -> None:
    """Otherwise a stale reason reads as describing the attempt in progress."""

    async def check() -> None:
        async with two_hrs() as (mine, _):
            application = await _an_upload(mine)
            await applications.mark_failed(mine, application.id, "the PDF had no text in it")
            application.status = ApplicationStatus.UPLOADED

            claimed = await applications.claim_for_processing(mine, application.id)

            assert claimed is not None
            assert claimed.failure_reason is None

    asyncio.run(check())


def test_the_last_failure_leaves_the_application_visibly_failed() -> None:
    """T11's rule: a job that keeps failing ends somewhere the HR can see,
    never silently dropped. taskiq's own answer at this point is a log line."""

    async def check() -> None:
        async with transaction() as db:
            mine = Scope(db, await register_hr(db, "mine@northwind.test"))
            application = await _an_upload(mine)

            await _on_error(db, mine, application.id, attempt=MAX_ATTEMPTS)

            assert application.status == ApplicationStatus.FAILED
            assert application.failure_reason == EXHAUSTED_REASON

    asyncio.run(check())


def test_a_failure_with_retries_left_leaves_the_application_alone() -> None:
    """The middleware runs on every failed attempt. Marking FAILED on the first
    would show the HR a verdict the next attempt then contradicts."""

    async def check() -> None:
        async with transaction() as db:
            mine = Scope(db, await register_hr(db, "mine@northwind.test"))
            application = await _an_upload(mine)
            assert await applications.claim_for_processing(mine, application.id) is not None

            await _on_error(db, mine, application.id, attempt=1)

            assert application.status == ApplicationStatus.PROCESSING

    asyncio.run(check())


def test_another_hrs_application_cannot_be_failed_by_a_crafted_task() -> None:
    """Labels come off a message in Redis, so they are input. The write goes
    through a `Scope` built from the task's own owner, which is why naming
    somebody else's application reaches nothing."""

    async def check() -> None:
        async with transaction() as db:
            mine = Scope(db, await register_hr(db, "mine@northwind.test"))
            theirs = Scope(db, await register_hr(db, "theirs@bluepeak.test"))
            application = await _an_upload(theirs)

            # A task owned by `mine`, naming an application owned by `theirs`.
            await _on_error(db, mine, application.id, attempt=MAX_ATTEMPTS)

            assert application.status == ApplicationStatus.UPLOADED
            assert application.failure_reason is None

    asyncio.run(check())


def test_a_task_about_no_application_is_ignored() -> None:
    """Not every task is about a CV. One without the labels has to pass through
    rather than raise inside the error path, which would lose the real error."""

    async def check() -> None:
        async with transaction() as db:
            middleware = FailApplicationMiddleware(_one_session(db))  # type: ignore[arg-type]
            message = TaskiqMessage(
                task_id="t", task_name="something-else", labels={}, args=[], kwargs={}
            )

            await middleware.on_error(message, _result(), RuntimeError("boom"))

    asyncio.run(check())


def test_every_task_retries_a_bounded_number_of_times() -> None:
    """Bounded, so a CV that cannot be read reaches the HR quickly rather than
    after twenty minutes of hope — and retried by default, because taskiq's
    default is the opposite and a forgotten label would be a CV dropped
    without a word."""
    middleware = retry_middleware()
    message = TaskiqMessage(task_id="t", task_name="probe", labels={}, args=[], kwargs={})

    assert middleware.default_retry_count == MAX_ATTEMPTS
    assert middleware.is_retry_on_error(message) is True


def test_the_configured_retry_delay_is_not_applied_yet() -> None:
    """**A gap, recorded where the next person will look** (T11.2b).

    `retry_middleware()` sets a growing delay and jitter, and reading it would
    lead anyone to believe retries are spread out. They are not: taskiq applies
    a delay through a schedule source, there is none, and the broker ignores the
    label it falls back to — so three attempts land inside milliseconds and a
    model that is briefly down burns all of them.

    Asserting the delay is *computed* would be the misleading test, because
    that number is thrown away. This asserts it is thrown away. **T11.2b
    deletes this test** and replaces it with one that measures the wait.
    """
    middleware = retry_middleware()

    assert middleware.schedule_source is None


async def _an_upload(scope: Scope) -> Application:
    job = await jobs.insert(
        scope, title="Senior Backend Engineer", description="Python.", status=JobStatus.OPEN
    )
    return await scope.insert(
        Application(
            job_id=job.id,
            cv_file_name="priya-sharma.pdf",
            cv_storage_uri="cvs/priya-sharma.pdf",
            cv_content_hash="e3b0c44298fc1c14",
        )
    )


def _one_session(session: AsyncSession) -> Callable[[], AbstractAsyncContextManager[AsyncSession]]:
    """A session factory handing back the session the test already owns.

    The middleware opens and commits a unit of work of its own, which is right
    on the worker's timeline and wrong inside a test that rolls everything
    back — so here it nests in the test's transaction and leaves the session
    open for the assertions that follow.
    """

    @asynccontextmanager
    async def factory() -> AsyncIterator[AsyncSession]:
        yield session

    return factory


async def _on_error(
    session: AsyncSession, scope: Scope, application_id: UUID, *, attempt: int
) -> None:
    """Drive the middleware the way the worker does, at a chosen attempt."""
    middleware = FailApplicationMiddleware(_one_session(session))  # type: ignore[arg-type]
    labels = dict(application_labels(application_id=application_id, hr_user_id=scope.hr_user_id))
    # What `SmartRetryMiddleware` writes on the message it re-sends, so this is
    # the shape the middleware really meets on every attempt after the first.
    labels["_retries"] = str(attempt - 1)
    message = TaskiqMessage(
        task_id=str(uuid4()), task_name="screen_cv", labels=labels, args=[], kwargs={}
    )
    await middleware.on_error(message, _result(), RuntimeError("the model timed out"))


def _result() -> TaskiqResult[object]:
    return TaskiqResult(is_err=True, return_value=None, execution_time=0.0, error=None)
