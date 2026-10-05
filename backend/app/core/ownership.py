"""Who a request is acting as, and the only way an owned row is read or written.

HR Mitra is multi-tenant and the tenant is the HR (D10), so "may I?" is always
"is this row mine?". Relying on every query to remember `WHERE hr_user_id = …`
is how a leak happens, it takes one forgotten clause, in one endpoint, to show
one customer another's candidates. So the filter is not something a repository
applies; it is something `Scope` applies for it, and a repository is given a
`Scope` instead of a session so that there is nothing else to run a query with.
"""

from collections.abc import Mapping, Sequence
from typing import Annotated, Any, TypeVar
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import ColumnExpressionArgument, Select, and_, func, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.core.db import Owned, db_session
from app.core.errors import UnauthenticatedError

OwnedT = TypeVar("OwnedT", bound=Owned)


class Scope:
    """A database session bound to one HR. Every owned read and write goes through it.

    Its methods take a model and criteria rather than a statement, and build the
    statement themselves: that is what makes the owner filter impossible to
    leave off, because there is no way to hand `Scope` a query that lacks one.
    The session stays private for the same reason.

    Constructed from the request by `caller_scope` below, and directly by code
    that has no request, the seed, and the worker that will screen CVs. Both
    have to answer "on whose behalf?" before they can read anything, which is
    the point.
    """

    def __init__(self, session: AsyncSession, hr_user_id: UUID) -> None:
        self._session = session
        self.hr_user_id = hr_user_id

    def _statement(
        self, model: type[OwnedT], criteria: tuple[ColumnExpressionArgument[bool], ...]
    ) -> Select[tuple[OwnedT]]:
        """The one place a statement against an owned table is built, so the
        owner filter is on every one of them by construction."""
        return select(model).where(model.hr_user_id == self.hr_user_id, *criteria)

    async def first(
        self,
        model: type[OwnedT],
        *criteria: ColumnExpressionArgument[bool],
        for_update: bool = False,
    ) -> OwnedT | None:
        """The caller's first matching row, or `None`, never another HR's.

        `None` rather than a "not yours" of any kind: a caller must not be able
        to tell a row that does not exist from one it may not see, which is why
        the answer above this is 404 and never 403.

        `for_update` locks the row until the transaction ends, for a caller
        that decides what to write from what it read.
        """
        statement = self._statement(model, criteria)
        if for_update:
            statement = statement.with_for_update()
        rows = await self._session.scalars(statement)
        return rows.first()

    async def all(
        self,
        model: type[OwnedT],
        *criteria: ColumnExpressionArgument[bool],
        order_by: ColumnExpressionArgument[Any] | None = None,
        limit: int | None = None,
    ) -> Sequence[OwnedT]:
        """Every matching row of the caller's. A list is where a missing owner
        filter shows up as someone else's data on the screen.

        `limit` is not optional in spirit: an unbounded list is a page that
        grows until it times out. The endpoint above decides the number, and
        the repository is where the default and the ceiling live.
        """
        statement = self._statement(model, criteria)
        if order_by is not None:
            statement = statement.order_by(order_by)
        if limit is not None:
            statement = statement.limit(limit)
        rows = await self._session.scalars(statement)
        return rows.all()

    async def newest_per(
        self,
        model: type[OwnedT],
        *criteria: ColumnExpressionArgument[bool],
        group: InstrumentedAttribute[Any],
        newest: InstrumentedAttribute[Any],
    ) -> Sequence[OwnedT]:
        """One row per distinct `group`, the one with the highest `newest`.

        `cv_screenings` is append-only and the latest row for an application is
        the decision that stands, so a list of applications needs the newest of
        each. Doing that by loading every screening and folding in Python is a
        query whose size nobody controls: a candidate re-screened a dozen times
        costs a dozen rows to answer a question about one.

        `DISTINCT ON` is PostgreSQL's own answer and is what the
        `(application_id, created_at)` index is shaped for. It is here rather
        than in a repository because the `ORDER BY` it needs has to lead with
        the grouping column, build that by hand next to a `WHERE` somebody
        wrote themselves and the owner filter is one edit away from being
        forgotten, which is the whole reason `Scope` builds its own statements.
        """
        statement = self._statement(model, criteria).distinct(group).order_by(group, newest.desc())
        rows = await self._session.scalars(statement)
        return rows.all()

    async def count(self, model: type[OwnedT], *criteria: ColumnExpressionArgument[bool]) -> int:
        """How many of the caller's rows match, never anybody else's.

        A count rather than `len(await self.all(...))`, because the one place
        this is wanted is an allowance (D10), and loading every row of every
        opening to find out how many there are is the shape that works until a
        customer is successful.
        """
        total = await self._session.scalar(
            select(func.count()).select_from(self._statement(model, criteria).subquery())
        )
        # `count()` over a subquery always returns a row; the fallback is for
        # the type, not for a case that happens.
        return total or 0

    async def count_each(
        self,
        model: type[OwnedT],
        groups: Mapping[str, Sequence[ColumnExpressionArgument[bool]]],
        *criteria: ColumnExpressionArgument[bool],
    ) -> dict[str, int]:
        """Several counts of the caller's matching rows in **one statement**,
        one `count(*) FILTER (WHERE ...)` per group, keyed like `groups`. An
        empty group counts every matching row.

        For a screen that shows a dozen numbers about one set of rows: a dozen
        `count` calls cost a dozen round trips and a dozen statements built in
        Python on every request, which the 2026-10-03 load test measured at
        134 ms of CPU for one opening's stats.
        """
        columns = [
            func.count().filter(and_(true(), *where)).label(name) for name, where in groups.items()
        ]
        statement = (
            select(*columns)
            .select_from(model)
            .where(model.hr_user_id == self.hr_user_id, *criteria)
        )
        row = (await self._session.execute(statement)).one()
        return {name: row._mapping[name] or 0 for name in groups}

    async def update(
        self,
        model: type[OwnedT],
        values: Mapping[str, Any],
        *criteria: ColumnExpressionArgument[bool],
    ) -> int:
        """Set `values` on every matching row of the caller's in one statement,
        and say how many. For a write across a pile of rows, which loading each
        one to change a column would make as slow as the pile is big."""
        statement = (
            update(model)
            .where(model.hr_user_id == self.hr_user_id, *criteria)
            .values(dict(values))
            .execution_options(synchronize_session=False)
        )
        result = await self._session.execute(statement)
        return int(result.rowcount or 0)  # type: ignore[attr-defined]

    async def insert(self, row: OwnedT) -> OwnedT:
        """Write a new row, owned by the caller.

        The owner is stamped here, over whatever the row carried: a repository
        cannot pass one in, so no request body can choose who a row belongs to.
        Flushed rather than committed, the row gets its id and defaults now,
        and the request boundary still decides what the unit of work is.
        """
        row.hr_user_id = self.hr_user_id
        self._session.add(row)
        await self._session.flush()
        return row


async def caller_hr_user_id(request: Request) -> UUID:
    """The HR this request is acting as.

    Put on `request.state` by `identify_caller` in the auth feature, which is
    applied to each router that has endpoints needing one. A router without it
    has no caller and answers 401, the safe way round, and loud enough that a
    router wired up without it fails its first test.
    """
    hr_user_id: UUID | None = getattr(request.state, "hr_user_id", None)
    if hr_user_id is None:
        raise UnauthenticatedError("Sign in to continue.")
    return hr_user_id


async def caller_scope(
    hr_user_id: Annotated[UUID, Depends(caller_hr_user_id)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> Scope:
    return Scope(session, hr_user_id)


# What a route handler depends on: `scope: CallerScope`. It gets no session of
# its own, so the scope is not one way to reach the data, it is the way.
CallerScope = Annotated[Scope, Depends(caller_scope)]

# For an endpoint that needs to know who is calling but reads no owned rows.
# `GET /auth/me` asks about the HR itself, and `hr_users` is the tenant rather
# than something a tenant owns, so there is nothing for a `Scope` to filter.
CallerId = Annotated[UUID, Depends(caller_hr_user_id)]
