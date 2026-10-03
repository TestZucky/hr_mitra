import asyncio
from collections import defaultdict
from typing import Any, cast
from uuid import UUID

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import Select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import uuid7
from app.core.errors import UnauthenticatedError
from app.core.ownership import CallerScope, Scope, caller_hr_user_id
from app.features.jobs import repository as jobs
from app.features.jobs.model import Job, JobStatus
from app.main import create_app


class NoRows:
    """What `scalars()` returns here, the rows are not what these tests are about."""

    def first(self) -> None:
        return None


class CountsRow:
    """A row of counts in which every count came back NULL."""

    def __init__(self) -> None:
        self._mapping: defaultdict[str, int | None] = defaultdict(lambda: None)


class OneRow:
    """What `execute()` returns for a row of counts."""

    def one(self) -> CountsRow:
        return CountsRow()


class RecordingSession:
    """Stands in for `AsyncSession`, keeping what the scope asked it to do.

    A fake rather than a database because the question here is what statement
    the scope builds, which is visible before anything is executed. Whether
    PostgreSQL then honours it is T05.2's, against two real HRs.
    """

    def __init__(self) -> None:
        self.statement: Select[Any] | None = None
        self.added: list[object] = []

    async def scalars(self, statement: Select[Any]) -> NoRows:
        self.statement = statement
        return NoRows()

    async def execute(self, statement: Select[Any]) -> "OneRow":
        self.statement = statement
        return OneRow()

    def add(self, row: object) -> None:
        self.added.append(row)

    async def flush(self) -> None:
        """The scope flushes so a new row gets its id; the commit is not its own."""


def scope_for(hr_user_id: UUID, session: RecordingSession) -> Scope:
    return Scope(cast(AsyncSession, session), hr_user_id)


def test_a_read_through_the_scope_carries_the_owner_filter() -> None:
    """`Scope.first` is the only way a repository reads an owned table, so the
    filter being applied there is the filter being applied everywhere."""
    owner = uuid7()
    session = RecordingSession()

    asyncio.run(jobs.get_by_title(scope_for(owner, session), "Data Analyst"))

    assert session.statement is not None
    compiled = session.statement.compile()
    assert "jobs.hr_user_id = " in str(compiled)
    # The caller's own id, not merely some id: a filter on the wrong value
    # would leak exactly as badly as no filter at all.
    assert owner in compiled.params.values()


def test_several_counts_in_one_query_carry_the_owner_filter_too() -> None:
    """`count_each` builds one statement of many counts; the owner filter is
    on it like every other read, and a missing count reads as zero."""
    owner = uuid7()
    session = RecordingSession()

    counts = asyncio.run(
        scope_for(owner, session).count_each(
            Job, {"all": [], "open": [Job.status == JobStatus.OPEN]}
        )
    )

    assert counts == {"all": 0, "open": 0}
    assert session.statement is not None
    compiled = session.statement.compile()
    assert "jobs.hr_user_id = " in str(compiled)
    assert "FILTER (WHERE" in str(compiled)
    assert owner in compiled.params.values()


def test_a_row_is_written_to_the_caller_not_to_the_owner_it_arrived_with() -> None:
    """The reason the repository takes no `hr_user_id`: whatever a row carries
    when it reaches the scope, it is stored as the caller's."""
    caller, someone_else = uuid7(), uuid7()
    session = RecordingSession()
    smuggled = Job(
        hr_user_id=someone_else,
        title="Data Analyst",
        description="SQL and dashboards.",
        status=JobStatus.DRAFT,
    )

    written = asyncio.run(scope_for(caller, session).insert(smuggled))

    assert written.hr_user_id == caller
    assert session.added == [written]


def test_a_request_with_no_caller_cannot_get_a_scope() -> None:
    """Until T06.2 signs anyone in this is every request, which is the safe way
    round: a scoped endpoint refuses rather than reading as nobody."""
    with pytest.raises(UnauthenticatedError):
        asyncio.run(caller_hr_user_id(Request({"type": "http"})))


def test_the_caller_is_the_hr_the_request_is_acting_as() -> None:
    caller = uuid7()
    request = Request({"type": "http"})
    request.state.hr_user_id = caller

    assert asyncio.run(caller_hr_user_id(request)) == caller


def test_a_route_that_asks_for_a_scope_is_refused_when_there_is_no_caller() -> None:
    """The wiring, in a real app: a handler that wants owned data gets a 401
    instead of running as nobody. It never opens a session either, the caller
    is resolved first, so an unauthenticated request costs no connection.
    """
    app = create_app(Settings())

    @app.get("/only-mine")
    async def only_mine(scope: CallerScope) -> dict[str, str]:
        raise AssertionError("the handler must not run without a caller")

    response = TestClient(app).get("/only-mine")

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHENTICATED"
