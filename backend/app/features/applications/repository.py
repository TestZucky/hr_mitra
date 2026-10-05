"""Every query and write against `applications`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a worker cannot be handed a task that reaches into another
HR's candidates.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, cast
from uuid import UUID

from sqlalchemy import (
    ColumnExpressionArgument,
    CursorResult,
    Date,
    Select,
    and_,
    column,
    func,
    not_,
    or_,
    select,
)
from sqlalchemy import cast as sql_cast
from sqlalchemy import delete as sql_delete
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import Scope
from app.features.applications.model import Application, ApplicationStatus, AttentionPile

# The statuses a queued task may pick up. UPLOADED is the ordinary case;
# PROCESSING is a task that was already claimed and whose worker then died,
# which the stream redelivers and which must be allowed to run again.
CLAIMABLE = (ApplicationStatus.UPLOADED, ApplicationStatus.PROCESSING)

# The states a CV can be stuck in. The same two, and not by coincidence: these
# are the rows the pipeline still owes an answer for (T28.3).
UNFINISHED = (ApplicationStatus.UPLOADED, ApplicationStatus.PROCESSING)


async def get_by_id(scope: Scope, application_id: UUID) -> Application | None:
    """`None` for another HR's application, exactly as for one that was never
    created."""
    return await scope.first(Application, Application.id == application_id)


async def claim_for_processing(scope: Scope, application_id: UUID) -> Application | None:
    """Take this application for screening, or `None` if there is nothing to do.

    **This is the idempotency key.** A Redis stream redelivers a message whose
    worker died before acknowledging it, so a task must expect to run twice,
    and screening a CV twice means paying for a second model call and writing a
    second decision nobody asked for.

    Rather than a lock in Redis, which can be lost exactly when the worker
    holding it dies, the claim is the row's own status. An application that has
    already been SCREENED, or that the HR has since SHORTLISTED or REJECTED, is
    not claimable and the redelivered task returns having changed nothing.

    PROCESSING *is* claimable, deliberately: it is what a dead worker leaves
    behind, and refusing it would strand the CV in a status it never leaves.

    **The row is locked while the status is read and set.** A plain read lets a
    late copy of the task see PROCESSING while the first copy is committing its
    decision, then write PROCESSING over SCREENED and screen the CV again. With
    the lock, the late copy waits for that commit and reads the decision.
    """
    application = await scope.first(Application, Application.id == application_id, for_update=True)
    if application is None or application.status not in CLAIMABLE:
        return None

    application.status = ApplicationStatus.PROCESSING
    # Cleared on a fresh attempt, so a reason left by a previous failure cannot
    # be read as describing this one.
    application.failure_reason = None
    return application


async def mark_failed(scope: Scope, application_id: UUID, reason: str) -> Application | None:
    """Give up on this application, with something the HR can read.

    Returns `None` when there is no such application of the caller's, a task
    can outlive the row it was about, and a failure to record a failure is not
    worth raising over.

    **Only a CV still in flight is failed.** The screening task goes on past
    the decision, to send a passing candidate their interview link, so it can
    run out of retries on a row that is already SCREENED or in the telephonic
    round. Failing that row would replace a decision with "could not read this
    CV", so anything past UPLOADED and PROCESSING is left as it is, and `None`
    says nothing was failed.
    """
    application = await get_by_id(scope, application_id)
    if application is None or application.status not in UNFINISHED:
        return None

    application.status = ApplicationStatus.FAILED
    application.failure_reason = reason
    return application


async def by_content_hash(
    scope: Scope, job_id: UUID | None, content_hash: str
) -> Application | None:
    """The application this job already has for these exact bytes, if any,
    or, for `job_id=None`, one of the CVs with no opening (T35.1).

    What T14.1 reports a duplicate from. The unique constraint on
    `(job_id, cv_content_hash)` is what actually enforces it, this read is how
    the upload answers "you already sent this one" instead of letting the
    insert fail. Scoped like everything else, so it cannot be used to ask
    whether another HR has seen a file.
    """
    return await scope.first(
        Application, of_job(job_id), Application.cv_content_hash == content_hash
    )


# How much of a CV the search looks at. A name and a file name are short; the
# skills are a parsed list. **The CV's full text is deliberately not searched**,
# it would match the word "Python" in a covering letter that says the
# candidate is learning it, and a list that answers a skill search with people
# who once mentioned a skill is worse than one that answers with nobody.
def matching_text(search: str) -> ColumnExpressionArgument[bool]:
    """Rows whose candidate name, email, file name or parsed skills contain this.

    One parameter across four fields rather than four parameters, because an
    HR looking for "Priya", "priya@…" or "Kubernetes" types into the same box
    and does not think of themselves as doing different things.

    The file name is in there because **a CV nobody has parsed is named by its
    file** (T14.4): leaving it out would make the rows that are hardest to
    identify the ones that cannot be found.

    `ILIKE` with the term anywhere in the value. Not a full-text index: that is
    a different query with different behaviour (stemming, ranking), and it is
    worth adding when there is a corpus to measure it against rather than
    guessing at one.
    """
    pattern = f"%{_escaped(search)}%"
    # Lateral, so each row's skills are expanded only for that row. A NULL or a
    # non-array `cv_parsed_data` yields no rows rather than an error, which is
    # every application until T16 has read it.
    # The element's type is spelled out: without it the column comes back
    # untyped and `["value"]` is not an operator SQLAlchemy will build.
    skills = (
        func.jsonb_array_elements(Application.cv_parsed_data["skills"])
        .table_valued(column("value", JSONB))
        .lateral()
    )
    has_skill = (
        select(1)
        .select_from(skills)
        .where(
            func.jsonb_typeof(Application.cv_parsed_data["skills"]) == "array",
            skills.c.value["value"].astext.ilike(pattern, escape="\\"),
        )
        .exists()
    )
    return or_(
        Application.candidate_name.ilike(pattern, escape="\\"),
        Application.candidate_email.ilike(pattern, escape="\\"),
        Application.cv_file_name.ilike(pattern, escape="\\"),
        has_skill,
    )


def _escaped(search: str) -> str:
    """`%` and `_` are wildcards to `ILIKE`, and a search box is where somebody
    types a literal one. Without this, `_` matches any character and a search
    for `priya_cv` quietly matches more than it says."""
    return search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def of_job(job_id: UUID | None) -> ColumnExpressionArgument[bool]:
    """This opening's applications, or, for `None`, the ones with no opening
    (T35.1). Here rather than written out at each call site, so the list, the
    page count and the stats cannot drift apart.

    `IS NULL` spelled out for `None`: `job_id = NULL` is never true in SQL, so
    comparing with it would quietly match nothing."""
    return Application.job_id.is_(None) if job_id is None else Application.job_id == job_id


def with_status(status: ApplicationStatus) -> ColumnExpressionArgument[bool]:
    return Application.status == status


def without_status(status: ApplicationStatus) -> ColumnExpressionArgument[bool]:
    return Application.status != status


def with_status_in(statuses: Collection[ApplicationStatus]) -> ColumnExpressionArgument[bool]:
    return Application.status.in_(list(statuses))


def with_id_in(application_ids: Collection[UUID]) -> ColumnExpressionArgument[bool]:
    return Application.id.in_(list(application_ids))


def last_decided(decided: Select[tuple[UUID]]) -> ColumnExpressionArgument[bool]:
    """Applications in the set this subquery names, built by `cv_screenings`,
    because which screening counts is that feature's rule (T20.1)."""
    return Application.id.in_(decided)


def ids_of_job(scope: Scope, job_id: UUID) -> Select[tuple[UUID]]:
    """This opening's applications, as a subquery for another feature to narrow
    its own rows by. Filtered on the owner by hand, as every subquery is."""
    return select(Application.id).where(
        Application.hr_user_id == scope.hr_user_id, Application.job_id == job_id
    )


def named_by(subquery: Select[tuple[UUID]]) -> ColumnExpressionArgument[bool]:
    """Applications in the set another feature's subquery names."""
    return Application.id.in_(subquery)


def in_active(openings: Select[tuple[UUID]]) -> ColumnExpressionArgument[bool]:
    """Applications in one of these openings, from `jobs`, or in none: a CV
    that matched no opening has no opening to close."""
    return or_(Application.job_id.is_(None), Application.job_id.in_(openings))


def not_done_in(pile: AttentionPile) -> ColumnExpressionArgument[bool]:
    """Applications the HR has not marked done in this overview pile."""
    return Application.attention_done.is_distinct_from(pile)


async def mark_done(
    scope: Scope, pile: AttentionPile, *criteria: ColumnExpressionArgument[bool]
) -> int:
    """Mark every matching application done in this pile, and say how many."""
    return await scope.update(Application, {"attention_done": pile}, *criteria)


def bar_of_each(scope: Scope | None, bars: Select[tuple[UUID, int]]) -> Select[tuple[UUID, int]]:
    """Each application in an opening, with that opening's bar (D23), as a
    subquery. `bars` is each opening's, from `jobs`; an application in no
    opening has no row, which `cv_screenings` reads as "no bar". `scope` None
    is every HR's, for the owner's counts.
    """
    bar = bars.subquery()
    each = select(Application.id, bar.c.min_match_percent).join(bar, bar.c.id == Application.job_id)
    return each if scope is None else each.where(Application.hr_user_id == scope.hr_user_id)


def or_in(
    predicate: ColumnExpressionArgument[bool], statuses: Sequence[ApplicationStatus]
) -> ColumnExpressionArgument[bool]:
    """This, or an application at one of these statuses."""
    return or_(predicate, Application.status.in_(statuses))


def unless_in(
    predicate: ColumnExpressionArgument[bool], statuses: Sequence[ApplicationStatus]
) -> ColumnExpressionArgument[bool]:
    """This, for an application at none of these statuses."""
    return and_(predicate, not_(Application.status.in_(statuses)))


def not_in(screened: Select[tuple[UUID]]) -> ColumnExpressionArgument[bool]:
    """Applications the subquery does **not** name. What "pending" is: no
    screening at all, whatever the row's status says."""
    return Application.id.not_in(screened)


async def list_page(
    scope: Scope,
    *criteria: ColumnExpressionArgument[bool],
    after: UUID | None,
    limit: int,
    oldest_first: bool = False,
) -> Sequence[Application]:
    """One page of applications, newest first unless asked otherwise.

    Keyset, not offset, for the reason `jobs` is: `id` is a uuid7, so it
    already sorts by the moment the row was made, and paging on it means a CV
    uploaded while somebody is reading cannot shunt the next page and make them
    see a row twice, or miss one. That matters more here than on jobs, because
    this is the list a screen **polls** while a batch is being uploaded.

    **The sort is over the same column the cursor is**, which is what keeps
    paging correct: reversing it reverses the comparison too. Sorting by
    anything else, a name, a decision, needs a cursor of that column *and*
    the id to break ties, and nothing has asked for one (T20.1).

    Returns up to `limit` rows; the caller asks for one more than it needs to
    find out whether another page exists.
    """
    page = list(criteria)
    if after is not None:
        page.append(Application.id > after if oldest_first else Application.id < after)

    order = Application.id.asc() if oldest_first else Application.id.desc()
    return await scope.all(Application, *page, order_by=order, limit=limit)


async def all_matching(
    scope: Scope, *criteria: ColumnExpressionArgument[bool]
) -> Sequence[Application]:
    """Every one of the caller's applications that matches, to change each,
    one opening's worth, which is bounded by what an HR uploads to it."""
    return await scope.all(Application, *criteria)


async def count_matching(scope: Scope, *criteria: ColumnExpressionArgument[bool]) -> int:
    """How many of the caller's applications match, for the stats a screen
    shows above the list, which until now were counted in the browser from one
    page of a hundred (T14.4)."""
    return await scope.count(Application, *criteria)


async def count_each(
    scope: Scope,
    groups: Mapping[str, Sequence[ColumnExpressionArgument[bool]]],
    *criteria: ColumnExpressionArgument[bool],
) -> dict[str, int]:
    """Several counts of the caller's matching applications in one query, for
    an opening's stats."""
    return await scope.count_each(Application, groups, *criteria)


async def insert(
    scope: Scope,
    *,
    job_id: UUID | None,
    cv_file_name: str,
    cv_storage_uri: str,
    cv_content_hash: str,
) -> Application:
    """One uploaded CV, before the worker has looked at it.

    `status` is left to the column's own default of UPLOADED, the row is a
    file and nothing more until a task claims it.
    """
    return await scope.insert(
        Application(
            job_id=job_id,
            cv_file_name=cv_file_name,
            cv_storage_uri=cv_storage_uri,
            cv_content_hash=cv_content_hash,
        )
    )


@dataclass(frozen=True, slots=True)
class Stuck:
    """How many CVs are in one pipeline state, and how long the oldest has been."""

    state: ApplicationStatus
    waiting: int
    oldest_seconds: float


async def backlog(db: AsyncSession) -> list[Stuck]:
    """What the pipeline has not finished with, across the whole system (T28.3).

    **Deliberately not scoped, and the only read here that is not.** This
    answers a question about the *service*, is the worker running?, and an
    alert cannot be per-HR: nobody is watching one customer's queue. What makes
    that safe is what it returns: two numbers per state and no rows, so there is
    nothing here that belongs to anybody.

    Both numbers, because neither alone is worth waking somebody for. A hundred
    CVs in the queue is a busy afternoon; **one CV that has waited an hour is a
    worker that is not running**, and the age is what tells the two apart.

    Ages come from the database's own clock, not the app's: three containers
    with three slightly wrong clocks would otherwise report three different
    backlogs for the same row.
    """
    oldest = func.min(Application.updated_at)
    rows = await db.execute(
        select(
            Application.status,
            func.count().label("waiting"),
            func.extract("epoch", func.now() - oldest).label("oldest_seconds"),
        )
        .where(Application.status.in_(UNFINISHED))
        .group_by(Application.status)
    )
    found = {
        str(status): (int(waiting), float(oldest_seconds or 0.0))
        for status, waiting, oldest_seconds in rows.all()
    }
    # Every state, every time, including the ones with nothing in them. A gauge
    # that simply stops being reported keeps its last value in most systems,
    # which is how a backlog that cleared goes on paging somebody.
    return [Stuck(state, *found.get(state, (0, 0.0))) for state in UNFINISHED]


async def stranded(db: AsyncSession, older_than: timedelta, limit: int) -> list[tuple[UUID, UUID]]:
    """CVs still UPLOADED this long after they last changed, as `(id, owner)`.

    **Deliberately not scoped**, like `backlog` above: the sweep that reads
    this is a fact about the pipeline, not an action on anybody's behalf, and
    nothing reachable from a request calls it. Ids and owners only, which is
    what a task about each one is sent with.

    `updated_at` rather than `created_at`, so a CV the HR asked to screen again
    counts from that moment. The age is the database's own clock, as in
    `backlog`.
    """
    rows = await db.execute(
        select(Application.id, Application.hr_user_id)
        .where(
            Application.status == ApplicationStatus.UPLOADED,
            Application.updated_at < func.now() - older_than,
        )
        .order_by(Application.updated_at)
        .limit(limit)
    )
    return [(application_id, hr_user_id) for application_id, hr_user_id in rows.all()]


async def due_for_purge(db: AsyncSession, cutoff: datetime, limit: int) -> Sequence[Application]:
    """Applications past their retention period that still hold the candidate.

    **Deliberately not scoped**, like `backlog` above and for the same kind of
    reason: retention is a fact about the system, not an action on anybody's
    behalf. Nothing reachable from a request calls it.

    `cv_storage_uri IS NOT NULL` is what makes this safe to run again. The
    purge nulls it last, so a row that has been through already is not selected
    a second time, and a crash between the file and the row leaves the row
    selected, which is the direction that loses nothing.

    `limit` so one run is bounded: a first purge over a year of rows should be
    several passes rather than one transaction holding every one of them.
    """
    rows = await db.scalars(
        select(Application)
        .where(Application.created_at < cutoff, Application.cv_storage_uri.is_not(None))
        .order_by(Application.created_at)
        .limit(limit)
    )
    return rows.all()


async def for_candidate(
    scope: Scope, *, email: str | None, phone: str | None
) -> Sequence[Application]:
    """Every one of the caller's applications belonging to one person (T30.2).

    **Through `Scope`, unlike the retention sweep above.** This one is reachable
    from a request, so the owner filter has to be the structural one, an HR
    erasing a candidate must not be able to reach into another HR's pipeline by
    knowing an address.

    Either identifier matches, and both are matched exactly. `candidate_email`
    is `citext`, so case is already not a difference; a phone number is not
    normalised anywhere in this product, so "+91 98765 43210" and
    "+919876543210" are two different people to this query. The address is the
    identifier an erasure request actually arrives with.

    **A candidate already forgotten by retention cannot be found here**, because
    the columns this matches on are null, which is right: there is nothing left
    of them to erase.
    """
    matches = [
        criterion
        for criterion, value in (
            (Application.candidate_email == email, email),
            (Application.candidate_phone_number == phone, phone),
        )
        if value
    ]
    if not matches:
        return []
    return await scope.all(Application, or_(*matches))


async def delete_by_ids(db: AsyncSession, application_ids: Sequence[UUID]) -> int:
    """Remove these applications, and their screenings by cascade.

    Takes ids rather than criteria, and a session rather than a `Scope`, because
    **the ownership question was already answered**: every id here came out of
    `for_candidate` above, which is owner-filtered by construction. A `DELETE`
    built from criteria here would be a second place the filter could be
    forgotten.

    `cv_screenings.application_id` is `ON DELETE CASCADE`, checked against the
    database, not the comment beside it, so the evidence quoted from the CV
    goes with the row rather than being left behind the way retention once left
    it.
    """
    if not application_ids:
        return 0

    removed: CursorResult[Any] = cast(
        "CursorResult[Any]",
        await db.execute(sql_delete(Application).where(Application.id.in_(application_ids))),
    )
    return removed.rowcount


async def upload_counts(db: AsyncSession) -> tuple[int, int, int, int]:
    """Every CV, those uploaded in the last 7 and 30 days, and those that could
    not be screened, every HR's, in one pass.

    **Deliberately not scoped**, like `backlog` above: it is for the owner
    dashboard (T41), and four numbers belong to nobody. `FAILED` is the state
    now, so a CV retried and screened since is not counted as a failure.
    """
    row = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(Application.created_at >= func.now() - timedelta(days=7)),
                func.count().filter(Application.created_at >= func.now() - timedelta(days=30)),
                func.count().filter(Application.status == ApplicationStatus.FAILED),
            )
        )
    ).one()
    return row[0], row[1], row[2], row[3]


async def uploads_per_day(db: AsyncSession, days: int) -> list[tuple[date, int]]:
    """CVs uploaded on each of the last `days` days, today included, oldest first.

    **Every day, including the empty ones**: the series is generated in the
    database and the CVs joined onto it, so a quiet day is a zero on the chart
    rather than a gap it draws straight across. Days are UTC dates, on the
    database's clock. Not scoped, for the owner dashboard (T41).
    """
    today = sql_cast(func.timezone("UTC", func.now()), Date)
    uploaded_on = sql_cast(func.timezone("UTC", Application.created_at), Date)
    recent = (
        select(uploaded_on.label("day"))
        # A day's slack, so the first day of the window is whole whatever the
        # hour; the join below keeps only the days asked for.
        .where(Application.created_at >= func.now() - timedelta(days=days + 1))
        .subquery()
    )
    calendar = select(
        sql_cast(
            func.generate_series(today - (days - 1), today, timedelta(days=1)),
            Date,
        ).label("day")
    ).subquery()
    rows = await db.execute(
        select(calendar.c.day, func.count(recent.c.day))
        .select_from(calendar.outerjoin(recent, recent.c.day == calendar.c.day))
        .group_by(calendar.c.day)
        .order_by(calendar.c.day)
    )
    return [(day, int(count)) for day, count in rows.all()]


async def counts_per_owner(db: AsyncSession, hr_user_ids: Collection[UUID]) -> dict[UUID, int]:
    """How many CVs each of these HRs has uploaded, in one grouped query.
    **Not scoped**, for the owner's per-HR table (T41). An HR with none is
    absent."""
    rows = await db.execute(
        select(Application.hr_user_id, func.count())
        .where(Application.hr_user_id.in_(hr_user_ids))
        .group_by(Application.hr_user_id)
    )
    return {hr_user_id: int(count) for hr_user_id, count in rows.all()}


async def failure_reasons(db: AsyncSession, application_ids: Collection[UUID]) -> dict[UUID, str]:
    """The HR-facing reason of each of these applications that failed, in one
    query. **Not scoped**, for the owner's queue view (T42): it is the sentence
    the HR was shown, written to hold nothing read out of the CV."""
    rows = await db.execute(
        select(Application.id, Application.failure_reason).where(
            Application.id.in_(application_ids), Application.failure_reason.is_not(None)
        )
    )
    return {application_id: str(reason) for application_id, reason in rows.all()}
