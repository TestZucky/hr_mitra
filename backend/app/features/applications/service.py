"""The rules about CVs sent to an opening, with no idea that HTTP exists."""

import logging
from collections.abc import Awaitable, Callable, Collection, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import Select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import documents, rate_limit
from app.core.countries import INDIA, currency_of
from app.core.documents import IncomingFile, UnreadableDocument
from app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    UnprocessableError,
)
from app.core.llm import LlmClient, LlmError, ModelUnavailableError, load_prompt
from app.core.ownership import Scope
from app.core.queue import TaskQueue
from app.core.storage import ObjectNotFound, ObjectStore
from app.features.applications import candidates, questions, repository, screening
from app.features.applications import rate_limit as limits
from app.features.applications.model import Application, ApplicationStatus, AttentionPile
from app.features.applications.screening import application_labels
from app.features.audit_logs import service as audit_logs
from app.features.cv_screenings import matching
from app.features.cv_screenings import service as cv_screenings
from app.features.cv_screenings.model import ScreeningDecision
from app.features.cv_screenings.rubric import Place
from app.features.hr_users import service as hr_users
from app.features.hr_users.service import Usage
from app.features.jobs import service as jobs
from app.features.jobs.model import Job, JobStatus, WorkMode

logger = logging.getLogger(__name__)

# What this event is called in `audit_logs`. Never reword one in use: the trail
# is read by matching on it.
CV_UPLOADED = "application.cv_uploaded"
SCREENING_RETRIED = "application.screening_retried"
CV_DOWNLOADED = "application.cv_downloaded"
CANDIDATE_ERASED = "application.candidate_erased"
SHORTLISTED = "application.shortlisted"
REJECTED_BY_HR = "application.rejected"
MOVED_TO_TELEPHONIC_ROUND = "application.moved_to_telephonic_round"
# The HR moving on a candidate the AI rejected (2026-09-29), in place of the
# step's own action, so every override can be counted.
OVERRODE_AI = "application.ai_rejection_overridden"
# A PASS moving itself on (D23): not a person's decision, so not in the audit
# trail, logged, so the move is still traceable to the screening behind it.
ADVANCED_ON_PASS = "application.advanced_on_pass"  # noqa: S105 - an event name
# A candidate the HR had rejected, brought back by a lower bar (2026-09-27).
REVIVED_BY_BAR = "application.revived_by_bar"

ENTITY = "application"

# Not an audit action, nobody did this, the worker did. A log event only: an
# audit row answers "who changed this", and the answer here is "the extractor".
CV_TEXT_EXTRACTED = "application.cv_text_extracted"
CV_UNREADABLE = "application.cv_unreadable"

# Below this much text, there is nothing to screen against. A scanned CV is a
# picture of a CV: it parses and yields nothing, or a few characters from a
# header somebody typed. A real one has a name, a way to reach them and some
# history, hundreds of characters before it says anything at all. Set low on
# purpose: the cost of guessing high is telling an HR their candidate cannot be
# read when the CV was merely terse.
MIN_CV_CHARS = 100

# Not audit actions, nobody did these, the worker did.
CV_SCREENED = "application.screened"
CV_NOT_SCREENED = "application.not_screened"
CANDIDATE_PARSED = "application.candidate_parsed"
CANDIDATE_NOT_PARSED = "application.candidate_not_parsed"
CV_MATCHED = "application.matched"
CV_NOT_MATCHED = "application.not_matched"
CV_NOT_A_CV = "application.not_a_cv"
QUESTIONS_WRITTEN = "application.prescreen_questions_written"
QUESTIONS_FAILED = "application.prescreen_questions_failed"
INTERVIEW_QUESTIONS_WRITTEN = "application.interview_questions_written"
INTERVIEW_QUESTIONS_FAILED = "application.interview_questions_failed"

# What a phone number keeps once the formatting a CV used is taken off. The
# column wants E.164 because T22 dials it, and **this does not get all the way
# there**: a number written without a country code cannot be turned into one
# without guessing the country, and guessing wrong dials a stranger. So the
# separators go, a leading `00` becomes `+`, and anything still ambiguous is
# stored as the CV wrote it, for T22 to finish, with the HR in front of it.
_PHONE_SEPARATORS = str.maketrans("", "", " -().\u00a0")

# What the HR reads when the CV could not be read. **A REVIEW, not a
# failure** (T15): the system did not break, it genuinely cannot read this
# file, and the candidate deserves a person rather than being dropped. OCR is
# out of scope for V1, so the honest next step is somebody opening the file.
UNREADABLE_CV_REASON = (
    "We could not read any text from this CV. It is most likely a scan or a "
    "photo. Open the file to screen this candidate yourself."
)

# What the HR reads about a CV uploaded from the jobs list that fits none of
# their openings (T35.1). A REJECT, as agreed: it is kept, and listed, but
# it is not a candidate for anything they are hiring for today.
NO_MATCH_REASON = (
    "None of your open openings is this candidate's line of work, so the CV "
    "was not screened against one."
)

# The same CV, when nothing could be read out of it to match with. **A REVIEW,
# not a REJECT**, a model that failed to read the candidate is thin evidence,
# and the product does not reject on thin evidence (T17).
UNREAD_FOR_MATCHING_REASON = (
    "We could not read enough of this CV to match it to an opening. Open the "
    "file to decide yourself."
)

# The prefix every CV object is stored under, and what prod's lifecycle rules
# match on (T30). A literal from here, never anything a caller sends.
CV_FOLDER = "cvs"

# How many recruiting openings one read of a CV sent without an opening is
# asked about. Each adds its requirements to the prompt and an answer per
# requirement to the reply, so the call grows with them; past this the newest
# are asked about, which is also the tie-break between two that fit equally.
MAX_OPENINGS_PER_READ = 10

# How many CVs one request may carry. The number the product promises, an HR
# drops a folder of a hundred on an opening and walks away, and a ceiling, so
# a request cannot ask this instance to open ten thousand files. A batch above
# it is refused whole rather than truncated: silently screening the first
# hundred of five hundred is worse than saying no.
MAX_CV_FILES = 100

# The most one CV may weigh. Generous for a document that is mostly text, and
# small enough that a hundred of them fit inside `MAX_REQUEST_BYTES` with room
# to spare. Checked per file, where the answer can name the file, the request
# limit can only say the request was too big.
MAX_CV_BYTES = 5 * 1024 * 1024

_UNVERIFIED = "Confirm your email address before uploading CVs."
_UNVERIFIED_RETRY = "Confirm your email address before screening CVs."
_NO_FILES = "Attach at least one CV."
_TOO_MANY_FILES = f"Send at most {MAX_CV_FILES} CVs at a time."

# Per-file refusals. These reach the HR beside the file's own name, so each one
# says what is wrong with *that* file and what to do about it.
_EMPTY_FILE = "This file is empty."
_UNSUPPORTED_FILE = "A CV must be a PDF or a Word (.docx) document."
_FILE_TOO_LARGE = f"This file is larger than the {MAX_CV_BYTES // (1024 * 1024)} MB limit."
_DUPLICATE = "This CV has already been sent to this opening."
_NOTHING_RECRUITING = (
    "None of your openings is taking CVs. Publish one, or resume a paused one, then send CVs to it."
)
_UNNAMED_FILE = "cv"


@dataclass(frozen=True, slots=True)
class ApplicationDetail:
    """One CV and everything a person needs to decide about it.

    The opening travels with it because `GET /applications/{id}` has no job in
    its path, and the screenings because the history is the point rather than a
    byproduct, a retry leaves the old decision in place (T17.4), and a changed
    answer is only visible if both are kept.
    """

    application: Application
    # `None` for a CV that matched no opening (T35.1).
    job: Job | None
    # Newest first, so the one that stands is `[0]`, each against the
    # opening's bar as it is now (D23).
    screenings: Sequence[cv_screenings.Standing]


@dataclass(frozen=True)
class Rejected:
    """One file of the batch that was not taken, and why.

    `index` is the file's position in the request. It is what a client matches
    a refusal back to the file it picked: two files dragged from two folders can
    carry the same name, and then the name alone does not identify either.
    """

    index: int
    file_name: str
    code: str
    message: str


@dataclass(frozen=True)
class Accepted:
    """One file of the batch that became an application."""

    index: int
    application: Application


async def upload_cvs(
    db: AsyncSession,
    scope: Scope,
    client: Redis,
    store: ObjectStore,
    queue: TaskQueue,
    claims: async_sessionmaker[AsyncSession],
    ip: str,
    job_id: UUID | None,
    *,
    files: list[IncomingFile],
    free_cv_allowance: int,
) -> tuple[list[Accepted], list[Rejected]]:
    """Take a batch of CVs for one of the caller's openings, or for none.

    **`job_id=None` is an upload from the jobs list** (T35.1): the CVs are
    stored with no opening, and the worker matches each one to the open
    opening it fits best (`screen_cv`) before screening it. Everything
    else about the batch is the same, the allowance included.

    Raises `ForbiddenError` for an unconfirmed address or an exhausted
    allowance, `NotFoundError` for a job that is not the caller's,
    `ConflictError` for one that is closed, and `UnprocessableError` for a
    batch that is empty or too large. Those are refusals of the **request**.

    Everything wrong with one *file* is not: a batch of a hundred CVs with one
    PNG in it is ninety-nine screenings and one line saying which file was not a
    CV, because sending the whole folder again to fix one of them is not an
    answer an HR would accept. So the per-file outcome is returned rather than
    raised, and the caller reports it.

    Files are handled **one at a time, all the way through**: read, checked,
    stored, written down. The batch may weigh fifty megabytes, most of which
    Starlette has spooled to disk, and reading them all up front to store them
    in parallel would pull every byte into this instance's memory at once. The
    cost is that a hundred CVs is a hundred sequential uploads to the bucket,
    which is seconds rather than one, worth paying against an instance that
    falls over when four HRs upload together.
    """
    if not await hr_users.has_verified_email(db, scope.hr_user_id):
        # The other half of what an unproven address must not be able to spend
        # (D4, T06.4). 403 rather than 404: the caller is who they say they are
        # and may simply not do this yet, which is something they can fix.
        raise ForbiddenError(_UNVERIFIED, code="EMAIL_NOT_VERIFIED")

    if not files:
        raise UnprocessableError(
            _NO_FILES, code="NO_FILES", errors=[{"field": "files", "message": "is empty"}]
        )
    if len(files) > MAX_CV_FILES:
        raise UnprocessableError(
            _TOO_MANY_FILES,
            code="TOO_MANY_FILES",
            errors=[{"field": "files", "message": f"must be at most {MAX_CV_FILES} files"}],
        )

    # **The ownership check.** The foreign key only says `jobs.id` exists, not
    # whose it is, so without this an application can be attached to another
    # HR's opening (T10). Through the jobs service, which answers 404 for
    # somebody else's exactly as for one that never existed.
    if job_id is not None:
        job = await jobs.get(scope, job_id)
        if job.archived_at is not None:
            # An archived opening is one the HR has put away. Taking CVs for it
            # would spend their allowance on a job they cannot see.
            raise ConflictError(
                "This job is archived. Restore it before sending more CVs.", code="JOB_ARCHIVED"
            )
        if job.status == JobStatus.CLOSED:
            # The same answer attaching a job description gets, for the same
            # reason: a closed opening is a record of what happened, not one to
            # keep sending candidates to.
            raise ConflictError("This job is closed.", code="JOB_CLOSED")
        if job.status == JobStatus.DRAFT:
            # Reviewed and published first (T36): a draft's requirements are
            # the ones nobody has looked at yet, and screening against them is
            # screening against a guess.
            raise ConflictError("Publish this opening before sending CVs to it.", code="JOB_DRAFT")
        if job.status == JobStatus.HOLD:
            # Paused is the HR saying the opening is not recruiting right now,
            # so it takes no CVs until they resume it, the same rule the jobs
            # list's upload follows, which only places CVs in OPEN ones.
            raise ConflictError(
                "This opening is paused. Resume it before sending more CVs.", code="JOB_ON_HOLD"
            )
    elif not await jobs.open_for_matching(scope):
        # A CV sent without an opening is placed in one that is recruiting.
        # With none, every CV in the batch would be read, paid for and filed
        # as matching nothing, so the batch is refused before any of that.
        raise ConflictError(_NOTHING_RECRUITING, code="NO_OPEN_JOBS")

    # Before the allowance and before a byte is stored, so a refused caller
    # costs nothing, the same order as the login guard, and the reason it works.
    await rate_limit.guard(client, limits.CV_UPLOAD, hr_user_id=scope.hr_user_id, ip=ip)

    await _claim_allowance(db, claims, scope, len(files), free_cv_allowance)

    accepted: list[Accepted] = []
    rejected: list[Rejected] = []
    # The hashes of this request's own files, so two copies of one CV in one
    # batch are caught before the second reaches the database.
    seen: set[str] = set()

    try:
        for index, file in enumerate(files):
            outcome = await _take_one(db, scope, store, queue, ip, job_id, index, file, seen)
            if isinstance(outcome, Rejected):
                rejected.append(outcome)
            else:
                accepted.append(outcome)
    except BaseException:
        # The claim has already committed and this request's rows are about to
        # roll back, so none of the batch was used. BaseException, so a
        # cancelled request gives it back too.
        await _give_back(claims, scope, len(files))
        raise
    # The batch was claimed whole, so the allowance is refused before a byte is
    # stored; what was turned away, a duplicate or a file that is not a CV,
    # uses none of it.
    await _give_back(claims, scope, len(rejected))

    # Counts and ids only. A CV's filename is usually the candidate's own name,
    # which is not something logs are allowed to hold.
    logger.info(
        "CVs uploaded",
        extra={
            "event": CV_UPLOADED,
            "hrUserId": str(scope.hr_user_id),
            "jobId": str(job_id) if job_id else None,
            "accepted": len(accepted),
            "rejected": len(rejected),
        },
    )
    return accepted, rejected


class Narrowing(StrEnum):
    """What a list may be narrowed to on the decision the engine reached.

    Four values where `ScreeningDecision` has three: **PENDING is the absence
    of one**, and it is the state an HR most wants to single out, it is the
    pile that still needs the machine, or that the machine could not read. It
    is not a decision, so it is not in that enum, and it is spelled here rather
    than as an empty string in the query because a filter nobody can name is a
    filter nobody uses.
    """

    # ruff reads a constant named PASS as a password left in the source.
    PASS = "PASS"  # noqa: S105
    REVIEW = "REVIEW"
    REJECT = "REJECT"
    PENDING = "PENDING"


# Past the AI analysis, on the candidate's own line (D23). **A candidate here
# reads as a PASS**, however they got here: a REVIEW the HR moved on is one the
# HR passed, and a PASS whose bar was raised later has already been put
# through. Rejected is not here: it says nothing about how the analysis went.
MOVED_ON = (ApplicationStatus.TELEPHONIC_ROUND, ApplicationStatus.SHORTLISTED)

_MOVED_ON_REASON = "Moved on past the AI analysis, so counted as a pass."


def _as_it_reads(
    application: Application, standing: cv_screenings.Standing
) -> cv_screenings.Standing:
    """The standing as the HR is shown it: a PASS once the candidate has
    moved on, with what the bar says now kept after it."""
    if application.status not in MOVED_ON or standing.decision == ScreeningDecision.PASS:
        return standing
    return replace(
        standing,
        decision=ScreeningDecision.PASS,
        reason=f"{_MOVED_ON_REASON} At your bar now: {standing.reason}",
    )


@dataclass(frozen=True, slots=True)
class Filters:
    """How a candidate list has been narrowed. Every field optional, and all of
    them combine with AND, which is what a person means when they tick two
    boxes."""

    decision: Narrowing | None = None
    # The pipeline's state, or the HR's own verdict. A different question from
    # `decision`: "has anybody looked at this yet" against "what did the engine
    # say", and both are asked (T10.1).
    status: ApplicationStatus | None = None
    # One term over the candidate, the file name and the parsed skills.
    search: str | None = None
    # Where the interview is (D21), as a subquery from `interviews`, which owns
    # what "unsure" and "expired" mean. Only a candidate still in the
    # telephonic round: one the HR has moved since has been decided.
    interviewed: Select[tuple[UUID]] | None = None
    # The other way round: in the telephonic round and never sent a link, so
    # the HR has to call them (NO_LINK). The set is every candidate ever sent
    # one, from `interviews`, and the list keeps the ones outside it.
    never_invited: Select[tuple[UUID]] | None = None
    # Only openings still in use, open or on hold and not archived, and CVs in
    # no opening: what the overview counts, since a closed opening's
    # candidates wait on nobody.
    active: bool = False
    # Leave out the candidates the HR marked done in this overview pile.
    undone: AttentionPile | None = None

    def criteria(self, scope: Scope) -> list[Any]:
        """As predicates on `applications`.

        The decision ones are built by `cv_screenings` because which screening
        counts is that feature's rule, and they are subqueries rather than
        lists of ids so the cost does not grow with how much an HR has
        uploaded, a page stays one query however many CVs were considered.
        """
        found: list[Any] = []
        if self.decision is Narrowing.PENDING:
            found.append(repository.not_in(cv_screenings.screened(scope)))
        elif self.decision is not None:
            # As it stands against each row's own opening's bar (D23), which
            # is why the bars go in: `cv_screenings` owns the rule, and this
            # feature knows which opening each CV is in.
            standing = repository.last_decided(
                cv_screenings.standing_as(
                    scope,
                    repository.bar_of_each(scope, jobs.bars(scope)),
                    ScreeningDecision(self.decision),
                )
            )
            # And a candidate who has moved on reads as a PASS, whatever the
            # bar says now, see `MOVED_ON`.
            found.append(
                repository.or_in(standing, MOVED_ON)
                if self.decision is Narrowing.PASS
                else repository.unless_in(standing, MOVED_ON)
            )
        if self.status is not None:
            found.append(repository.with_status(self.status))
        else:
            # A file that was not a CV is nobody's candidate, so it is only
            # listed, or counted, when asked for by name.
            found.append(repository.without_status(ApplicationStatus.NOT_A_CV))
        if self.search:
            found.append(repository.matching_text(self.search))
        if self.interviewed is not None:
            found.append(repository.named_by(self.interviewed))
            found.append(repository.with_status(ApplicationStatus.TELEPHONIC_ROUND))
        if self.never_invited is not None:
            found.append(repository.not_in(self.never_invited))
            found.append(repository.with_status(ApplicationStatus.TELEPHONIC_ROUND))
        if self.active:
            found.append(repository.in_active(jobs.active(scope)))
        if self.undone is not None:
            found.append(repository.not_done_in(self.undone))
        return found


@dataclass(frozen=True, slots=True)
class Stats:
    """The counts above a candidate list, from the database rather than from
    the page below it.

    **They were counted in the browser** from one page of a hundred (T14.4),
    which was true only because the free allowance is a quarter of that. The
    numbers here describe the whole opening, so a list showing twenty rows and
    a total of four hundred is no longer a contradiction.

    Ignores the filters on purpose: these are what the filters are *chosen*
    from, and a count that changed as you narrowed would be the size of the
    page you are already looking at.
    """

    total: int
    passed: int
    review: int
    rejected: int
    pending: int
    # The telephonic round (D21), per candidate. Invited splits three ways:
    # attended, still holding a link that works, and not attended (the link
    # ran out, or the HR moved them before a call).
    invited: int
    attended: int
    waiting: int
    not_attended: int
    # The latest completed call's score. Attended less these three is still
    # being scored.
    call_passed: int
    call_unsure: int
    call_failed: int
    shortlisted: int


@dataclass(frozen=True, slots=True)
class Calls:
    """The telephonic round's sets, as subqueries, built by `interviews`, which
    owns what each means and which this feature cannot import."""

    invited: Select[tuple[UUID]]
    attended: Select[tuple[UUID]]
    still_open: Select[tuple[UUID]]
    passed: Select[tuple[UUID]]
    unsure: Select[tuple[UUID]]
    failed: Select[tuple[UUID]]


async def list_page(
    scope: Scope,
    job_id: UUID,
    *,
    after: UUID | None,
    limit: int,
    filters: Filters | None = None,
    oldest_first: bool = False,
) -> tuple[Sequence[Application], dict[UUID, cv_screenings.Standing], UUID | None]:
    """A page of one opening's applications, what each was last decided to be,
    and the cursor for the next page.

    Raises `NotFoundError` for a job that is not the caller's, the same answer
    uploading to it gives, and for the same reason: a 403 would confirm the id
    is real.

    Asks the repository for one more row than the page holds. That extra row is
    never returned, it is only how the answer to "is there more?" is obtained
    without counting the whole table to find out.

    The decisions come from `cv_screenings`, through its own service, because
    **the latest screening is the one that stands** and that rule belongs to
    that feature rather than being spelled out again here. One query for the
    page and one for its decisions, whatever the page size, **and whatever it
    is filtered by**: narrowing happens in the database, so a page of twenty is
    twenty rows however many were considered.
    """
    # The ownership check, before any application is read. The applications
    # themselves are scoped too, so this is not what makes the read safe, it is
    # what makes an opening that is not the caller's answer 404 rather than an
    # empty page, which is a different and misleading thing to say.
    await jobs.get(scope, job_id)
    return await _page(
        scope,
        [repository.of_job(job_id)],
        after=after,
        limit=limit,
        filters=filters,
        oldest_first=oldest_first,
    )


# What the list across openings is narrowed to (T37): every opening's (None),
# one opening's (a job id), or the CVs that matched none ("none").
Opening = UUID | Literal["none"] | None


@dataclass(frozen=True, slots=True)
class CandidatePage:
    """A page of the list across openings: the rows, what each was last decided
    to be, the opening each is in, and the cursor for the next page."""

    applications: Sequence[Application]
    screenings: dict[UUID, cv_screenings.Standing]
    # Keyed by job id. A row with no opening has none here, which is what it
    # means.
    openings: dict[UUID, Job]
    next_cursor: UUID | None


async def list_across_openings(
    scope: Scope,
    *,
    opening: Opening,
    after: UUID | None,
    limit: int,
    filters: Filters | None = None,
    oldest_first: bool = False,
) -> CandidatePage:
    """Every candidate of the caller's, across every opening (T37).

    `opening` narrows it: `None` is all of them, a job id is that opening's,
    404 if it is not the caller's, as its own list answers, and `"none"` is
    the CVs sent from the jobs list that matched no opening (T35.1).

    The same paging and filters as an opening's own list, plus the opening
    each row is in, read through the jobs service in one query for the whole
    page, whatever the page holds, it is three queries and a fourth for the
    titles.
    """
    if opening is None:
        where = []
    elif isinstance(opening, UUID):
        await jobs.get(scope, opening)
        where = [repository.of_job(opening)]
    else:
        where = [repository.of_job(None)]

    page, screenings, next_cursor = await _page(
        scope, where, after=after, limit=limit, filters=filters, oldest_first=oldest_first
    )
    job_ids = {application.job_id for application in page if application.job_id is not None}
    return CandidatePage(
        applications=page,
        screenings=screenings,
        openings=await jobs.by_ids(scope, job_ids),
        next_cursor=next_cursor,
    )


async def _page(
    scope: Scope,
    where: list[Any],
    *,
    after: UUID | None,
    limit: int,
    filters: Filters | None,
    oldest_first: bool,
) -> tuple[Sequence[Application], dict[UUID, cv_screenings.Standing], UUID | None]:
    """One page under these predicates and filters, its decisions, and the
    cursor for the next.

    Asks for one more row than the page holds, only to learn whether there is
    another page, never returned.
    """
    narrowed = (filters or Filters()).criteria(scope)
    found = await repository.list_page(
        scope,
        *where,
        *narrowed,
        after=after,
        limit=limit + 1,
        oldest_first=oldest_first,
    )
    page = found[:limit]
    next_cursor = page[-1].id if len(found) > limit else None
    return page, await standings_of(scope, page), next_cursor


def bar_of_every_application() -> Select[tuple[UUID, int]]:
    """Every application's bar across every HR (D23), for the owner's counts
    (T41), unscoped, and naming nobody."""
    return repository.bar_of_each(None, jobs.every_bar())


async def standings_of(
    scope: Scope, applications: Sequence[Application]
) -> dict[UUID, cv_screenings.Standing]:
    """The screening that stands for each of these, against its own opening's
    bar (D23), keyed by application, and absent for one never screened. Two
    queries whatever the page holds: the screenings, and the openings' bars."""
    screenings = await cv_screenings.latest_screenings_of(
        scope, [application.id for application in applications]
    )
    openings = await jobs.by_ids(
        scope, {application.job_id for application in applications if application.job_id}
    )
    return {
        application.id: _as_it_reads(
            application,
            cv_screenings.stand(
                screenings[application.id],
                openings[application.job_id].min_match_percent
                if application.job_id in openings
                else None,
            ),
        )
        for application in applications
        if application.id in screenings
    }


async def stats(scope: Scope, job_id: UUID, calls: Calls) -> Stats:
    """How this opening's CVs are doing, counted in the database, from the
    upload to the shortlist.

    **One query**, a `count(*) FILTER` per number, through `Scope` so the owner
    filter is still built for it. It was a dozen separate counts, and building
    a dozen statements on every request made this the most expensive screen in
    the 2026-10-03 load test (134 ms of CPU for one opening).

    Raises `NotFoundError` for an opening that is not the caller's, like the
    list it sits above.
    """
    await jobs.get(scope, job_id)

    def decided(narrowing: Narrowing | None = None) -> list[Any]:
        return Filters(decision=narrowing).criteria(scope)

    counts = await repository.count_each(
        scope,
        {
            "total": decided(),
            "passed": decided(Narrowing.PASS),
            "review": decided(Narrowing.REVIEW),
            "rejected": decided(Narrowing.REJECT),
            "pending": decided(Narrowing.PENDING),
            "invited": [repository.named_by(calls.invited)],
            "attended": [repository.named_by(calls.attended)],
            # Not attended yet but may still: a completed call wins over a new link.
            "waiting": [
                repository.named_by(calls.still_open),
                repository.not_in(calls.attended),
            ],
            "call_passed": [repository.named_by(calls.passed)],
            "call_unsure": [repository.named_by(calls.unsure)],
            "call_failed": [repository.named_by(calls.failed)],
            "shortlisted": [repository.with_status(ApplicationStatus.SHORTLISTED)],
        },
        repository.of_job(job_id),
    )
    return Stats(
        total=counts["total"],
        passed=counts["passed"],
        review=counts["review"],
        rejected=counts["rejected"],
        pending=counts["pending"],
        invited=counts["invited"],
        attended=counts["attended"],
        waiting=counts["waiting"],
        not_attended=counts["invited"] - counts["attended"] - counts["waiting"],
        call_passed=counts["call_passed"],
        call_unsure=counts["call_unsure"],
        call_failed=counts["call_failed"],
        shortlisted=counts["shortlisted"],
    )


async def _take_one(
    db: AsyncSession,
    scope: Scope,
    store: ObjectStore,
    queue: TaskQueue,
    ip: str,
    job_id: UUID | None,
    index: int,
    file: IncomingFile,
    seen: set[str],
) -> Accepted | Rejected:
    """One file: read it, check it, store it, write the row, queue the work."""
    file_name = documents.clean_file_name(file.filename) or _UNNAMED_FILE
    # Bounded by `MAX_REQUEST_BYTES`, which has already turned away a body too
    # big to hold, so this reads a file that is known to fit in memory.
    data = await file.read()

    if not data:
        return Rejected(index, file_name, "EMPTY_FILE", _EMPTY_FILE)
    if len(data) > MAX_CV_BYTES:
        return Rejected(index, file_name, "FILE_TOO_LARGE", _FILE_TOO_LARGE)

    content_type = documents.document_type(data)
    if content_type is None:
        return Rejected(index, file_name, "UNSUPPORTED_FILE_TYPE", _UNSUPPORTED_FILE)

    content_hash = documents.content_hash(data)
    if content_hash in seen or await repository.by_content_hash(scope, job_id, content_hash):
        return Rejected(index, file_name, "DUPLICATE_FILE", _DUPLICATE)

    # Stored before the row names it, as a JD is: a row pointing at an object
    # that was never written is a CV nobody can open, while an object nothing
    # points at costs a fraction of a cent until T30 sweeps it up.
    name = await store.put(folder=CV_FOLDER, data=data, content_type=content_type)

    try:
        # A savepoint, because the insert is the only thing here that can fail
        # on a race: two uploads of the same batch at the same moment both pass
        # the read above and `(job_id, cv_content_hash)` refuses the second
        # (T10.1). Without the savepoint that failure would poison the whole
        # transaction and lose the ninety-nine CVs that were fine.
        async with db.begin_nested():
            application = await repository.insert(
                scope,
                job_id=job_id,
                cv_file_name=file_name,
                cv_storage_uri=name,
                cv_content_hash=content_hash,
            )
    except IntegrityError:
        return Rejected(index, file_name, "DUPLICATE_FILE", _DUPLICATE)

    seen.add(content_hash)
    await audit_logs.record(
        db,
        action=CV_UPLOADED,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=application.id,
    )
    _queue_screening(queue, scope, application)
    return Accepted(index, application)


async def _claim_allowance(
    db: AsyncSession,
    claims: async_sessionmaker[AsyncSession],
    scope: Scope,
    arriving: int,
    allowance: int,
) -> None:
    """Take the batch out of the free allowance (D10), or refuse it.

    **Claimed, not counted.** Counting the rows let erasing a candidate hand
    their CVs back, and two uploads at once both saw the same count; the claim
    is a counter that only goes up, and a second upload that claims at the
    same moment waits for the first and then sees its number.

    **In a transaction of its own, committed at once.** The claim locks the
    person's usage row, and in the request's own transaction that lock was held
    for the whole upload, a hundred files put in the bucket one by one, tens
    of seconds, longer than the statement timeout. A second upload by the same
    person, or the worker claiming an interview for them, waited on it and
    failed. Committed here, the lock lasts one statement; what the batch does
    not use is given back by `_give_back` in the same way.

    **The whole batch is refused, not the part that fits.** Screening sixty of a
    hundred CVs and stopping is a decision the HR did not make and cannot see
    themselves making, the number left is in the message instead, so they can
    send that many.
    """
    async with claims() as session:
        claimed = await hr_users.claim(session, scope.hr_user_id, Usage.CVS, arriving, allowance)
        await session.commit()
    if claimed:
        return

    used = await hr_users.used(db, scope.hr_user_id, Usage.CVS)
    remaining = max(allowance - used, 0)
    raise ForbiddenError(
        _allowance_message(arriving, remaining, allowance), code="FREE_ALLOWANCE_EXHAUSTED"
    )


async def _give_back(claims: async_sessionmaker[AsyncSession], scope: Scope, amount: int) -> None:
    """Return part of a committed claim that the batch did not use, committed
    at once for the reason the claim is."""
    if amount <= 0:
        return
    async with claims() as session:
        await hr_users.release(session, scope.hr_user_id, Usage.CVS, amount)
        await session.commit()


def _allowance_message(arriving: int, remaining: int, allowance: int) -> str:
    """What the HR reads when a batch is refused: what happened, and what they can do.

    Two cases because they need different answers. With some left, the HR can
    send a smaller batch, so say exactly how many to remove. With none left there
    is nothing to do yet, so say so plainly, and that nothing already there is
    lost, rather than promise a way to get more that does not exist.
    """
    if remaining == 0:
        return (
            f"You've used all {allowance} free CVs on this account, so these weren't uploaded. "
            "Everything you've already screened is still here."
        )
    return (
        f"You have {_cvs(remaining)} left and this batch has {arriving}. "
        f"Remove {arriving - remaining} and upload again."
    )


def _cvs(count: int) -> str:
    return f"{count} free CV" if count == 1 else f"{count} free CVs"


def _queue_screening(queue: TaskQueue, scope: Scope, application: Application) -> None:
    """Ask the worker to screen this CV.

    Sent after the response, so a worker cannot reach the row before the
    transaction that wrote it commits, `TaskQueue` says why. The labels are
    read off the message by `FailApplicationMiddleware` without running the
    task, which is how a CV that runs out of retries still reaches the HR as
    FAILED.
    """
    queue.enqueue(
        screening.SCREENING_TASK,
        labels=application_labels(application_id=application.id, hr_user_id=scope.hr_user_id),
        application_id=str(application.id),
        hr_user_id=str(scope.hr_user_id),
    )


# How long a CV may sit at UPLOADED before the sweep sends it again. A healthy
# queue picks one up in seconds; this is long enough that the message a request
# published a moment ago is never mistaken for one that was lost.
STRANDED_AFTER = timedelta(minutes=10)

# The most one sweep sends, so a large backlog is several passes.
STRANDED_BATCH = 500


async def stranded_uploads(db: AsyncSession) -> list[tuple[UUID, UUID]]:
    """CVs whose screening was never queued, as `(id, owner)`: still UPLOADED
    after `STRANDED_AFTER`. The upload publishes after its commit, and a
    publish that fails there is only logged (`TaskQueue`), which left the CV at
    UPLOADED for good, where neither a retry nor a decision is allowed."""
    return await repository.stranded(db, STRANDED_AFTER, STRANDED_BATCH)


async def extract_cv_text(
    db: AsyncSession, scope: Scope, store: ObjectStore, application_id: UUID
) -> None:
    """The first worker step: turn one stored CV into text on its row (T15).

    Called on the worker, never in a request, it downloads a file and runs a
    parser. Nothing is raised for the HR to see because there is nobody there
    to see it; what this leaves behind is the row, which is what the list
    (T14.2) and the candidate table (T14.4) show.

    **A CV with no text in it is a REVIEW, not a failure.** A scan parses
    perfectly and says nothing, and OCR is out of scope for V1, so the
    candidate is sent to a person rather than dropped, which is the rule the
    whole screening engine is built on (T17). FAILED is for a file that could
    not be read *at all*: there the HR's move is to upload it again, and the
    reason says so.

    **An application that is gone is not an error.** A task outlives the row it
    is about when an account is closed, and the scope answers `None` for
    another HR's application exactly as for one that never existed, so this
    cannot be pointed at somebody else's CV either.

    On success the row keeps PROCESSING: there is text but no decision yet, and
    **T16 continues from here**. Nothing registers the task that calls this
    until T17.3, so no row reaches that state in production today.
    """
    application = await repository.claim_for_processing(scope, application_id)
    if application is None:
        # Already screened, already judged by the HR, or not theirs at all.
        logger.info(
            "no CV to read",
            extra={
                "event": CV_UNREADABLE,
                "hrUserId": str(scope.hr_user_id),
                "applicationId": str(application_id),
            },
        )
        return

    if application.cv_storage_uri is None:
        # Retention has purged the file (T30.1). The same end as a missing
        # object, and for a better-understood reason: there is nothing to read
        # and nothing a retry could find. A row this old being screened at all
        # means a task waited months in a queue, which is worth the line.
        await _mark_unreadable_file(db, scope, application)
        return

    try:
        data = await store.get(name=application.cv_storage_uri)
    except ObjectNotFound:
        # The row outlived the file. Not something a retry fixes and not
        # something the HR can act on beyond sending it again, so it ends as a
        # failure rather than as a decision nobody made.
        await _mark_unreadable_file(db, scope, application)
        return

    try:
        text = await documents.extract_text(data, documents.document_type(data) or "")
    except UnreadableDocument as exc:
        logger.warning(
            "a CV could not be read",
            extra={
                "event": CV_UNREADABLE,
                "hrUserId": str(scope.hr_user_id),
                "applicationId": str(application.id),
                "cause": exc.reason,
            },
        )
        await _send_to_a_human(db, scope, application)
        return

    if len(text.strip()) < MIN_CV_CHARS:
        # Parsed fine and said nothing: a scan, or a page of images.
        logger.info(
            "a CV had no text to read",
            extra={
                "event": CV_UNREADABLE,
                "hrUserId": str(scope.hr_user_id),
                "applicationId": str(application.id),
                "cause": "no_text",
                "characters": len(text.strip()),
            },
        )
        await _send_to_a_human(db, scope, application)
        return

    application.cv_parsed_text = text
    # The length and nothing else. The text *is* the candidate's CV, and a log
    # line is not somewhere it may end up.
    logger.info(
        "read the text out of a CV",
        extra={
            "event": CV_TEXT_EXTRACTED,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "characters": len(text),
        },
    )


async def _send_to_a_human(db: AsyncSession, scope: Scope, application: Application) -> None:
    """A CV nothing could read becomes a REVIEW against the application.

    SCREENED rather than FAILED: this *is* a decision, and it is the one the
    product is built to make when the evidence does not settle anything. The
    HR sees a REVIEW with a reason telling them to open the file, and gets
    the CV back (`_give_cv_back`).
    """
    await cv_screenings.record(
        scope,
        application_id=application.id,
        decision=ScreeningDecision.REVIEW,
        reason=UNREADABLE_CV_REASON,
    )
    application.status = ApplicationStatus.SCREENED
    await _give_cv_back(db, scope)
    await db.flush()


async def _mark_unreadable_file(db: AsyncSession, scope: Scope, application: Application) -> None:
    """The stored file is missing, which is ours and not the candidate's."""
    logger.error(
        "an application points at a CV that is not in the bucket",
        extra={
            "event": CV_UNREADABLE,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "cause": "object_missing",
        },
    )
    application.status = ApplicationStatus.FAILED
    application.failure_reason = "We lost track of this CV file. Please upload it again."
    await _give_cv_back(db, scope)
    await db.flush()


async def _give_cv_back(db: AsyncSession, scope: Scope) -> None:
    """Return the CV this application took from the allowance, because nothing
    could be read from it: a file with no text, a file that is gone, a CV the
    model never answered for, or a duplicate found only once it was placed
    (decided 2026-09-29). The HR got nothing for it.

    **Once per attempt, and a retry takes it again** (`retry_screening`): each
    of these ends is reached only from a row this attempt claimed, which is
    what keeps a redelivered task from giving it back twice, and a retry of
    one of them is a new screening to pay for."""
    await hr_users.release(db, scope.hr_user_id, Usage.CVS, 1)


async def fail_screening(
    db: AsyncSession, scope: Scope, application_id: UUID, reason: str
) -> Application | None:
    """Give up on a CV still in flight, with `reason` for the HR, and give its
    CV back. `None`, and nothing given back, when there was nothing to fail
    (`repository.mark_failed`)."""
    application = await repository.mark_failed(scope, application_id, reason)
    if application is not None:
        await _give_cv_back(db, scope)
    return application


async def screen_cv(db: AsyncSession, scope: Scope, llm: LlmClient, application_id: UUID) -> None:
    """Read a CV and decide it, in one model call (T16, T35.1, T17.3).

    The second and last worker step, picking up from `extract_cv_text` against
    the same claimed row. **One call reads the candidate and judges every
    requirement** (`candidates.read`), and everything after it is code:

    1. The candidate's facts go on the row, `cv_parsed_data` and the three
       `candidate_*` columns the candidate table shows (T14.4).
    2. **A CV sent without an opening is placed in one** (T35.1). The call was
       asked about every recruiting opening at once. **Only an opening that is
       the candidate's line of work may take it** (2026-10-05): a degree or a
       city every CV has is not a reason to place a cook in a developer
       opening. Of those, each is scored from the same answer
       (`cv_screenings.fit`) and the highest wins; ties go to the newest, the
       order they arrive in. Three ways that ends without an opening, each
       finished here: nothing could be read (REVIEW, a model that failed to
       read a candidate is not evidence against them), no opening is its line
       of work or nothing is recruiting (REJECT with
       `NO_MATCH_REASON`, kept and listed), or the winner already has this file
       (FAILED, naming the opening, as an upload there would have).
    3. The rules, the model's answers where the rules could not tell, and the
       policy decide, and the decision is recorded (T17.3).

    **A file that is not a CV is skipped** (2026-10-05), before any of that:
    the opening's own job description, caught in code before the model is
    asked, or anything the model says is not a CV. It ends NOT_A_CV, with no
    screening and no candidate details, and its CV is given back.

    **A CV that already reached a decision is left alone.** `extract_cv_text`
    sends an unreadable one to a person as a REVIEW and marks it SCREENED
    there; running on it again would pay a model to second-guess a row that has
    already been answered.

    **`LlmError` is not re-raised, unless the model is only unavailable.** A
    model that answered in a shape nobody can use is a thinner screening, not
    a failed one: the rules still run, every requirement they cannot settle is
    uncertain, and uncertainty is REVIEW. **`ModelUnavailableError` does
    propagate**, a timeout, 429 or 5xx the SDK could not ride out: turning an
    outage into a REVIEW would record a decision about the provider rather
    than the candidate, so the queue waits and asks again, and a CV the outage
    outlasts ends FAILED, which the HR can retry. The row stays PROCESSING in
    between, which the next attempt's claim takes, and the allowance was spent
    at upload, so a retry costs the HR nothing more. `PromptNotFoundError` is
    left to propagate: a prompt missing from the release is not something
    this application can recover from.
    """
    application = await repository.get_by_id(scope, application_id)
    if application is None or application.status != ApplicationStatus.PROCESSING:
        # **Not only "is there text?".** A redelivered task (T11.2a) arrives at
        # a row that already has a decision, and reading it again would pay for
        # a model call to overwrite what is there. PROCESSING is the claim
        # `extract_cv_text` took, and it is what says this CV is still in
        # flight.
        _log_not_screened(scope, application_id, "not_in_progress")
        return
    if not application.cv_parsed_text:
        _log_not_screened(scope, application_id, "no_text")
        return

    # Through the jobs service, not a query of its table. The opening the CV
    # was sent to, or every one that is recruiting, newest first, and no more
    # than the call is sized for.
    openings: Sequence[Job] = (
        [await jobs.get(scope, application.job_id)]
        if application.job_id is not None
        else (await jobs.open_for_matching(scope))[:MAX_OPENINGS_PER_READ]
    )
    copied = next(
        (
            job
            for job in openings
            if candidates.copies_job_description(application.cv_parsed_text, job.description)
        ),
        None,
    )
    if copied is not None:
        await _skip_not_a_cv(
            db, scope, application, f"the job description of {copied.title}", "jd_copy"
        )
        return

    read = await _read(scope, llm, application, openings, placing=application.job_id is None)
    if read and read.not_a_cv:
        await _skip_not_a_cv(db, scope, application, read.not_a_cv, "model")
        return
    parsed = read.parsed if read else None
    if read:
        application.cv_parsed_data = read.parsed
        _fill_contact_details(application, read.parsed)
        await db.flush()

    if application.job_id is None:
        placed = await _place(db, scope, application, openings, read)
        if placed is None:
            return
        job, answered = placed
    else:
        job = openings[0]
        answered = read.answered[0] if read else []

    requirements = job.requirements or []
    screening = await cv_screenings.screen(
        scope,
        application_id=application.id,
        requirements=requirements,
        parsed_data=parsed,
        answered=answered,
        model_name=read.model_name if read else None,
        prompt_version=read.prompt_version if read else None,
        profile=job.profile,
        place=Place(
            country=job.country or INDIA,
            remote=job.work_mode == WorkMode.REMOTE,
            needs_work_rights=job.needs_work_rights,
            sponsors_visa=job.sponsors_visa,
        ),
    )
    application.status = ApplicationStatus.SCREENED
    _advance_if_passing(scope, application, cv_screenings.stand(screening, job.min_match_percent))
    await db.flush()

    logger.info(
        "a CV was screened",
        extra={
            "event": CV_SCREENED,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "jobId": str(application.job_id),
            "decision": screening.decision,
        },
    )


async def _read(
    scope: Scope,
    llm: LlmClient,
    application: Application,
    openings: Sequence[Job],
    *,
    placing: bool,
) -> candidates.ReadCandidate | None:
    """The one model call, or `None` when it could not be had."""
    try:
        read = await candidates.read(
            llm,
            application.cv_parsed_text or "",
            [
                matching.Opening(
                    title=job.title,
                    # The requirements, then what the role profile adds to the
                    # score, judged in the same read (2026-10-02).
                    requirements=[
                        *(job.requirements or []),
                        *cv_screenings.scoring_items(job.profile),
                    ],
                )
                for job in openings
            ],
            placing=placing,
        )
    except ModelUnavailableError:
        # Not now rather than never: the queue retries the task (`screen_cv`).
        raise
    except LlmError as exc:
        # The type and nothing else: the message can quote the CV back, which
        # is the candidate's own data.
        logger.warning(
            "could not read the candidate out of a CV",
            extra={
                "event": CANDIDATE_NOT_PARSED,
                "hrUserId": str(scope.hr_user_id),
                "applicationId": str(application.id),
                "cause": type(exc).__name__,
            },
        )
        return None

    # Which fields were found, never what they said. A parsed name *is* the
    # candidate, and a log line is not somewhere they belong.
    logger.info(
        "read the candidate out of a CV",
        extra={
            "event": CANDIDATE_PARSED,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "found": sorted(key for key, value in read.parsed.items() if value),
            "skills": len(read.parsed["skills"]),
            "openings": len(openings),
            "model": read.model_name,
            "promptVersion": read.prompt_version,
        },
    )
    return read


async def _place(
    db: AsyncSession,
    scope: Scope,
    application: Application,
    openings: Sequence[Job],
    read: candidates.ReadCandidate | None,
) -> tuple[Job, list[matching.Resolved]] | None:
    """The opening a CV sent without one fits best, and the answers about it,
    or `None`, with the CV finished here, when it fits none (T35.1)."""
    if read is None:
        await _finish_unmatched(
            scope, application, ScreeningDecision.REVIEW, UNREAD_FOR_MATCHING_REASON, "unread"
        )
        return None

    best: tuple[Job, list[matching.Resolved]] | None = None
    best_score = -1
    for job, answered, fits in zip(openings, read.answered, read.role_fits, strict=True):
        # The role decides where a CV may go, the requirements only which of
        # those it goes to: "graduate" or a city matches half of all CVs.
        if not fits:
            continue
        score = cv_screenings.fit(job.requirements or [], read.parsed, answered)
        # Strictly greater, so the first of equals, the newest, keeps it.
        if score > best_score:
            best, best_score = (job, answered), score

    if best is None:
        await _finish_unmatched(
            scope, application, ScreeningDecision.REJECT, NO_MATCH_REASON, "no_fit"
        )
        return None

    job = best[0]
    if await repository.by_content_hash(scope, job.id, application.cv_content_hash):
        application.status = ApplicationStatus.FAILED
        application.failure_reason = f"This CV is already in {job.title}."
        await _give_cv_back(db, scope)
        await db.flush()
        _log_not_matched(scope, application, "duplicate")
        return None

    application.job_id = job.id
    await db.flush()
    logger.info(
        "a CV was matched to an opening",
        extra={
            "event": CV_MATCHED,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "jobId": str(job.id),
            "score": best_score,
        },
    )
    return best


async def _skip_not_a_cv(
    db: AsyncSession, scope: Scope, application: Application, what: str, cause: str
) -> None:
    """Set aside a file that is not a CV, `what` saying what it is instead,
    and give its CV back: the HR got no candidate for it."""
    application.status = ApplicationStatus.NOT_A_CV
    application.failure_reason = f"This looks like {what}, not a CV, so it was skipped."
    await _give_cv_back(db, scope)
    await db.flush()
    logger.info(
        "an uploaded file was not a CV",
        extra={
            "event": CV_NOT_A_CV,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "cause": cause,
        },
    )


def _log_not_screened(scope: Scope, application_id: UUID, cause: str) -> None:
    logger.info(
        "nothing to screen",
        extra={
            "event": CV_NOT_SCREENED,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application_id),
            "cause": cause,
        },
    )


def _fill_contact_details(application: Application, parsed: dict[str, Any]) -> None:
    """Copy the three the product reads as columns out of the parsed data.

    Duplicated on purpose, and the duplication is the point: `cv_parsed_data`
    is the answer with its evidence attached, and these are what a list query
    sorts and searches on (T20) and what T22 dials. A JSONB lookup in the
    middle of every one of those is a different and worse trade.

    Left as they are when a field is missing: null means "not found in the CV",
    which is what the candidate table already shows as an em dash.
    """
    application.candidate_name = _value(parsed["name"])
    application.candidate_email = _value(parsed["email"])
    application.candidate_phone_number = _dialable(_value(parsed["phone_number"]))


def _value(detail: dict[str, str] | None) -> str | None:
    return detail["value"] if detail else None


def _dialable(number: str | None) -> str | None:
    """A phone number with the CV's formatting taken off.

    Not full E.164, see `_PHONE_SEPARATORS`. What this does is remove the
    spaces, brackets and dashes a person typed, so that two CVs writing the
    same number differently store the same string.
    """
    if number is None:
        return None
    stripped = number.translate(_PHONE_SEPARATORS)
    if stripped.startswith("00"):
        stripped = f"+{stripped[2:]}"
    return stripped or None


async def _finish_unmatched(
    scope: Scope,
    application: Application,
    decision: ScreeningDecision,
    reason: str,
    cause: str,
) -> None:
    """Record why a CV has no opening, and take it out of the pipeline."""
    await cv_screenings.record(
        scope, application_id=application.id, decision=decision, reason=reason
    )
    application.status = ApplicationStatus.SCREENED
    _log_not_matched(scope, application, cause)


def _log_not_matched(scope: Scope, application: Application, cause: str) -> None:
    logger.info(
        "a CV matched no opening",
        extra={
            "event": CV_NOT_MATCHED,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "cause": cause,
        },
    )


# The statuses a screening may be asked for again. SCREENED is the ordinary
# case, the requirements changed, or the HR disagrees with the answer, and
# FAILED is the one the HR is most likely to press: a CV that fell over on a
# blip deserves another go.
RETRYABLE = (ApplicationStatus.SCREENED, ApplicationStatus.FAILED)


def _given_back(application: Application) -> bool:
    """Whether this CV's last screening gave it back (`_give_cv_back`): it
    failed, or it was decided with no text read from it, which only the
    unreadable REVIEW does. A CV retention emptied also has no text, and its
    retry fails for the missing file and gives it back again."""
    return application.status == ApplicationStatus.FAILED or (
        application.status == ApplicationStatus.SCREENED and application.cv_parsed_text is None
    )


def _no_cvs_to_retry(allowance: int) -> str:
    return (
        f"You've used all {allowance} free CVs on this account, so this CV can't be "
        "screened again. Everything you've already screened is still here."
    )


_ALREADY_SCREENING = "This CV is already being screened."
_STILL_SCREENING = "This CV is still being screened. Decide once it has finished."
_STILL_SCREENING_DELETE = "This CV is still being screened. Delete it once it has finished."
_ALREADY_DECIDED = (
    "You have already decided about this candidate. Screening it again would undo that."
)


async def retry_screening(
    db: AsyncSession,
    scope: Scope,
    client: Redis,
    queue: TaskQueue,
    ip: str,
    application_id: UUID,
    free_cv_allowance: int,
) -> Application:
    """Screen one CV again, from the beginning (T17.4).

    Raises `NotFoundError` for an application that is not the caller's, the
    same answer as for one that never existed, for the reason every read here
    gives it, `ForbiddenError` for an unconfirmed address, and `ConflictError`
    for a CV that is already in flight or that the HR has already judged.

    **The previous screening is kept.** `cv_screenings` is append-only, so a
    retry adds a row and the old decision stays readable beside it, which is
    what makes "the model used to say REJECT and now says REVIEW" a thing
    somebody can see rather than a thing that silently happened.

    The status goes back to UPLOADED because that is what the task's claim
    expects (T11.2a): a SCREENED row is not claimable, so a retry that left it
    alone would queue work the worker correctly refused to do. The parsed text
    and data are left where they are, the run overwrites them, and until it
    does, the old ones are better than a blank row on the HR's screen.

    **A candidate the HR has already shortlisted or rejected is refused.**
    `status` carries both the pipeline's state and the person's verdict, so
    resetting it would erase a decision somebody made. T19.2 owns that verdict;
    if re-screening after one is ever wanted, that is the story to decide how.

    **A CV that was given back is taken again** (`_given_back`), or the retry
    is refused 403 `FREE_ALLOWANCE_EXHAUSTED` when none are left: otherwise
    failing once would make every retry of that CV free.
    """
    # **The bound this endpoint did not have.** The free allowance counts
    # `applications` rows and a retry creates none, so asking for the same CV
    # again was limited by nothing at all while every call spent two model
    # calls. Counted before the row is even read.
    await rate_limit.guard(client, limits.SCREENING_RETRY, hr_user_id=scope.hr_user_id, ip=ip)

    if not await hr_users.has_verified_email(db, scope.hr_user_id):
        # Redundant today, uploading the CV needed a confirmed address and
        # verification is never taken away, but this spends a model call, and
        # every other thing that spends is fenced the same way (D4).
        raise ForbiddenError(_UNVERIFIED_RETRY, code="EMAIL_NOT_VERIFIED")

    application = await repository.get_by_id(scope, application_id)
    if application is None:
        raise NotFoundError("No such application.")

    if application.status in (ApplicationStatus.UPLOADED, ApplicationStatus.PROCESSING):
        raise ConflictError(_ALREADY_SCREENING, code="ALREADY_SCREENING")
    if application.status not in RETRYABLE:
        raise ConflictError(_ALREADY_DECIDED, code="ALREADY_DECIDED")
    if _given_back(application) and not await hr_users.claim(
        db, scope.hr_user_id, Usage.CVS, 1, free_cv_allowance
    ):
        raise ForbiddenError(_no_cvs_to_retry(free_cv_allowance), code="FREE_ALLOWANCE_EXHAUSTED")

    application.status = ApplicationStatus.UPLOADED
    # A reason left by the failure this is retrying would otherwise sit on a
    # row that is no longer failed.
    application.failure_reason = None

    await audit_logs.record(
        db,
        action=SCREENING_RETRIED,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=application.id,
    )
    _queue_screening(queue, scope, application)
    await db.flush()

    logger.info(
        "a screening was asked for again",
        extra={
            "event": SCREENING_RETRIED,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
        },
    )
    return application


_NOT_IN_AN_OPENING = "This CV is not in an opening, so there is no job to write questions for."
_NO_CV_TEXT = (
    "We could not read any text from this CV, so there is nothing to write questions from."
)
_QUESTIONS_UNAVAILABLE = "We could not write the questions just now. Try again in a minute."


async def write_prescreen_questions(
    db: AsyncSession,
    scope: Scope,
    client: Redis,
    llm: LlmClient,
    ip: str,
    application_id: UUID,
) -> ApplicationDetail:
    """Write the questions for a first call with this candidate, and keep them.

    **In the request, not on the worker.** The HR pressed a button and is
    waiting; one call at low effort answers in seconds, and a queue would add a
    poll and a spinner that says nothing more. Asking again writes a new set
    over the old one, that is what "regenerate" is for.

    Written from the CV (as its own message, T16.2), the opening's title,
    description and requirements, and **what this candidate's screening left
    open**, the requirements a first call most needs to settle.

    Raises `NotFoundError` for an application that is not the caller's,
    `ForbiddenError` for an unconfirmed address, `ConflictError` for a CV still
    being screened, one in no opening or one with no text, and
    `ServiceUnavailableError` when the model does not answer, nothing is
    written then, and the HR can press the button again.
    """
    # Before the row is read, like every other endpoint that spends.
    await rate_limit.guard(client, limits.PRESCREEN_QUESTIONS, hr_user_id=scope.hr_user_id, ip=ip)

    if not await hr_users.has_verified_email(db, scope.hr_user_id):
        raise ForbiddenError(_UNVERIFIED_RETRY, code="EMAIL_NOT_VERIFIED")

    application = await repository.get_by_id(scope, application_id)
    if application is None:
        raise NotFoundError("No such application.")
    if application.status in (ApplicationStatus.UPLOADED, ApplicationStatus.PROCESSING):
        raise ConflictError(_ALREADY_SCREENING, code="ALREADY_SCREENING")
    if application.job_id is None:
        raise ConflictError(_NOT_IN_AN_OPENING, code="NO_OPENING")
    if not application.cv_parsed_text:
        raise ConflictError(_NO_CV_TEXT, code="NO_CV_TEXT")

    job = await jobs.get(scope, application.job_id)
    unsettled = await _unsettled(scope, application.id)

    prompt = load_prompt(questions.PROMPT_NAME, questions.PROMPT_VERSION)
    try:
        completion = await llm.complete(
            prompt=questions.render(
                prompt.text,
                title=job.title,
                description=job.description,
                requirements=job.requirements,
                unsettled=unsettled,
            ),
            # The CV as its own message, never spliced into the prompt (T16.2).
            data=application.cv_parsed_text,
            prompt_version=prompt.version,
            expecting=questions.PrescreenQuestions,
            reasoning_effort=questions.REASONING_EFFORT,
        )
    except LlmError as exc:
        logger.warning(
            "could not write pre-screening questions",
            extra={
                "event": QUESTIONS_FAILED,
                "hrUserId": str(scope.hr_user_id),
                "applicationId": str(application.id),
                "cause": type(exc).__name__,
            },
        )
        raise ServiceUnavailableError(
            _QUESTIONS_UNAVAILABLE, code="QUESTIONS_UNAVAILABLE"
        ) from None

    application.prescreen_questions = questions.usable(completion.content)
    # In the trail, like a retry: it spends a model call and sends a
    # candidate's CV to a third party, and who asked is a question an erasure
    # request can ask.
    await audit_logs.record(
        db,
        action=QUESTIONS_WRITTEN,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=application.id,
    )
    await db.flush()
    # How many, never what: they are written from a candidate's CV.
    logger.info(
        "pre-screening questions written",
        extra={
            "event": QUESTIONS_WRITTEN,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "questions": len(application.prescreen_questions),
            "model": completion.model_name,
            "promptVersion": completion.prompt_version,
        },
    )
    # Read back rather than built from what is in hand: `updated_at` is the
    # database's, and it has just moved.
    return await detail(scope, application_id)


async def _unsettled(scope: Scope, application_id: UUID) -> list[str]:
    """What the latest screening left open for this candidate: the
    requirements a call most needs to settle."""
    screenings = await cv_screenings.history_of(scope, application_id)
    if not screenings:
        return []
    return [
        str(item.get("label", ""))
        for item in [*screenings[0].missing_requirements, *screenings[0].uncertain_requirements]
        if isinstance(item, dict)
    ]


async def interview_questions(
    scope: Scope, llm: LlmClient, application_id: UUID, count: int, asked: Sequence[str] = ()
) -> list[str]:
    """The technical questions for this candidate's voice interview (D21),
    written when their link is made: skills the job needs that their CV
    claims, then what the screening left open. **None of `asked`**, what
    earlier attempts of the call asked (2026-10-01), fallback included.

    **Never refuses a link.** A model that does not answer falls back to the
    technical ones of the questions written for the HR, if any, and the call
    goes ahead with fewer; it is logged, so a run of them is seen.
    """
    application = await repository.get_by_id(scope, application_id)
    if application is None or application.job_id is None:
        return []
    fallback = [
        text for text in questions.technical(application.prescreen_questions) if text not in asked
    ][:count]
    if not application.cv_parsed_text:
        return fallback
    job = await jobs.get(scope, application.job_id)
    prompt = load_prompt(questions.INTERVIEW_PROMPT_NAME, questions.INTERVIEW_PROMPT_VERSION)
    try:
        completion = await llm.complete(
            prompt=questions.render(
                prompt.text,
                title=job.title,
                description=job.description,
                requirements=job.requirements,
                unsettled=await _unsettled(scope, application.id),
                count=count,
                asked=asked,
                responsibilities=(job.profile or {}).get("responsibilities") or [],
            ),
            # The CV as its own message, never spliced into the prompt (T16.2).
            data=application.cv_parsed_text,
            prompt_version=prompt.version,
            expecting=questions.InterviewQuestions,
            reasoning_effort=questions.REASONING_EFFORT,
        )
    except LlmError as exc:
        logger.warning(
            "could not write the interview's questions",
            extra={
                "event": INTERVIEW_QUESTIONS_FAILED,
                "hrUserId": str(scope.hr_user_id),
                "applicationId": str(application.id),
                "cause": type(exc).__name__,
                "fallback": len(fallback),
            },
        )
        return fallback
    written = questions.spoken(completion.content, count)
    logger.info(
        "interview questions written",
        extra={
            "event": INTERVIEW_QUESTIONS_WRITTEN,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "questions": len(written),
            "model": completion.model_name,
            "promptVersion": completion.prompt_version,
        },
    )
    return written or fallback


async def detail(scope: Scope, application_id: UUID) -> ApplicationDetail:
    """One of the caller's applications, with its opening and its screenings.

    Raises `NotFoundError` for an application that is not the caller's, exactly
    as for one that never existed, the answer every read here gives, so that
    guessing an id cannot be used to find out which ones are real.

    **The latest screening is the newest `created_at`**, and that rule is read
    through `cv_screenings`' own service rather than derived again here: rows
    are append-only and `id` does not break a tie, because a uuid7 sorts by the
    millisecond and two in one millisecond sort at random (T10.2).

    Not recorded in the audit trail. This is the HR looking at their own
    dashboard; **opening the file is the action worth accounting for**, and
    that is `cv_download_url` below.
    """
    application = await repository.get_by_id(scope, application_id)
    if application is None:
        raise NotFoundError("No such application.")

    # Through the jobs service, not a query of its table.
    job = await jobs.get(scope, application.job_id) if application.job_id else None
    return ApplicationDetail(
        application=application,
        job=job,
        # The one that stands reads as the HR is shown it; the history is
        # each run against the bar, as the analysis went.
        screenings=[
            _as_it_reads(application, standing) if position == 0 else standing
            for position, standing in enumerate(
                cv_screenings.stand(screening, job.min_match_percent if job else None)
                for screening in await cv_screenings.history_of(scope, application.id)
            )
        ],
    )


async def require(scope: Scope, application_id: UUID) -> None:
    """`NotFoundError` unless this application is the caller's."""
    if await repository.get_by_id(scope, application_id) is None:
        raise NotFoundError("No such application.")


async def cv_download_url(
    db: AsyncSession, scope: Scope, store: ObjectStore, ip: str, application_id: UUID
) -> tuple[str, str]:
    """A short-lived link to one of the caller's CVs, and what to call it.

    **Its own endpoint rather than a field on the detail above**, for two
    reasons. A signed URL lasts fifteen minutes and a page can sit open far
    longer, so one minted at page load is a download button that quietly stops
    working. And this is the action worth recording: a CV is the personal data
    this product holds (D9, T30), the link outlives the request, and a trail
    that says who opened one is the thing an erasure request is answered with.

    Raises `NotFoundError` for an application that is not the caller's.
    """
    application = await repository.get_by_id(scope, application_id)
    if application is None:
        raise NotFoundError("No such application.")
    if application.cv_storage_uri is None:
        # Purged by retention (T30.1). **404 rather than a signed URL**: the
        # object is gone, and a link to it would be a download button that
        # hands the HR a 404 from GCS with nothing to explain it. The decision
        # this CV produced is still on the page; the CV itself is not.
        raise NotFoundError(
            "This CV has passed its retention period and is no longer stored.",
            code="CV_PURGED",
        )

    url = await store.download_url(
        name=application.cv_storage_uri, as_file_name=application.cv_file_name
    )
    await audit_logs.record(
        db,
        action=CV_DOWNLOADED,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=application.id,
    )
    logger.info(
        "a CV was downloaded",
        extra={
            "event": CV_DOWNLOADED,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
        },
    )
    return url, application.cv_file_name


def _advance_if_passing(
    scope: Scope,
    application: Application,
    standing: cv_screenings.Standing,
    *,
    revive: bool = False,
) -> bool:
    """A PASS goes straight on to the telephonic round (D23), nobody needs to
    decide what the bar already has. From SCREENED, and, when `revive` says so,
    from REJECTED: a lowered bar brings back a candidate the HR rejected on
    their CV (decided 2026-09-27). Anybody else a person has moved stays where
    they were put."""
    movable = application.status == ApplicationStatus.SCREENED or (
        revive and application.status == ApplicationStatus.REJECTED
    )
    if not movable or standing.decision != ScreeningDecision.PASS:
        return False
    if application.status == ApplicationStatus.REJECTED:
        logger.info(
            "a lower bar brought back a rejected candidate",
            extra={
                "event": REVIVED_BY_BAR,
                "hrUserId": str(scope.hr_user_id),
                "applicationId": str(application.id),
            },
        )
    application.status = ApplicationStatus.TELEPHONIC_ROUND
    logger.info(
        "a passing candidate moved on to the telephonic round",
        extra={
            "event": ADVANCED_ON_PASS,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "screeningId": str(standing.screening.id),
        },
    )
    return True


async def advance_passing(
    db: AsyncSession,
    scope: Scope,
    job_id: UUID,
    *,
    had_a_call: Callable[[UUID], Awaitable[bool]],
) -> list[UUID]:
    """Move on every candidate of this opening that passes now and has not
    been moved yet, for when the HR lowers the bar (D23). Raising it moves
    nobody back: whoever is in the telephonic round was put there, by the bar
    then or by a person. Returns the ones that moved, so each can be sent an
    interview link (D21).

    **A candidate the HR rejected comes back too** when they pass now
    (decided 2026-09-27): the rejection was about a CV the bar used to hold
    against them. Not one who `had_a_call`: rejected by the AI interview, or
    by the HR after hearing it, the reason was the call, and the bar says
    nothing about that. Asked of the interviews feature, which reads this one.
    """
    waiting = await repository.all_matching(
        scope,
        repository.of_job(job_id),
        repository.with_status_in((ApplicationStatus.SCREENED, ApplicationStatus.REJECTED)),
        *Filters(decision=Narrowing.PASS).criteria(scope),
    )
    standings = await standings_of(scope, waiting)
    moved = []
    for application in waiting:
        if application.id not in standings:
            continue
        revive = application.status == ApplicationStatus.REJECTED and not await had_a_call(
            application.id
        )
        if _advance_if_passing(scope, application, standings[application.id], revive=revive):
            moved.append(application.id)
    await db.flush()
    return moved


@dataclass(frozen=True, slots=True)
class InterviewSubject:
    """What the interview (D21) needs to know about a candidate, and nothing
    else of the row: whether they are in the telephonic round, how to reach and
    address them, and the role."""

    application_id: UUID
    in_telephonic_round: bool
    candidate_name: str | None
    candidate_email: str | None
    job_title: str
    job_location: str | None
    job_work_mode: str | None
    company: str | None
    # What the interviewer answers questions about the role from (2026-10-03):
    # the JD, and the form's experience and notice period.
    job_description: str
    job_experience: str | None
    job_notice_period: str | None
    # Where the opening is, as an ISO 3166 code (2026-10-07; the HR's country
    # before): the interviewer's voice and accent follow it.
    country: str
    # The ISO 4217 code its pay is in, which the call's salaries are read in.
    currency: str
    # The opening's salary band, whole units of `currency` per `salary_period`
    # (MONTH or YEAR), for the interview's scoring to compare an expectation
    # with (D21).
    # Unset on an old opening. Never sent to the candidate's page: the
    # interviewer holds them to the hike cap instead.
    salary_min: int | None
    salary_max: int | None
    salary_period: str | None
    # The most the interviewer says the opening offers over a candidate's
    # current salary, in percent, or `None` for no negotiation.
    max_hike_percent: int | None
    # The longest notice the role accepts, in days, from its profile; None when
    # the JD did not say. The call's notice answer is flagged against it.
    max_notice_days: int | None
    # The opening's AI phone screen switch (2026-10-02).
    ai_calls_enabled: bool
    # Where the CV says the candidate lives, an ISO 3166 code, or None when it
    # does not say (2026-10-11); and the opening's work-rights switches.
    candidate_country: str | None
    needs_work_rights: bool
    sponsors_visa: bool
    # The opening's bar, which also sets how strictly its calls are marked.
    min_match_percent: int
    # Where the opening is: a closed one has filled the role, and one that is
    # paused or archived takes no calls until the HR brings it back.
    job_closed: bool
    job_recruiting: bool


async def interview_subject(
    db: AsyncSession, scope: Scope, application_id: UUID
) -> InterviewSubject | None:
    """The candidate an interview is about, or `None` for one that is not the
    caller's or is in no opening, an interview is always for a role."""
    application = await repository.get_by_id(scope, application_id)
    if application is None or application.job_id is None:
        return None
    job = await jobs.get(scope, application.job_id)
    profile = await hr_users.profile_for(db, scope.hr_user_id)
    return InterviewSubject(
        application_id=application.id,
        in_telephonic_round=application.status == ApplicationStatus.TELEPHONIC_ROUND,
        candidate_name=application.candidate_name,
        candidate_email=application.candidate_email,
        job_title=job.title,
        job_location=job.location,
        job_work_mode=job.work_mode,
        company=profile.company_name if profile else None,
        job_description=job.description,
        job_experience=job.experience,
        job_notice_period=job.notice_period,
        country=job.country or INDIA,
        currency=job.currency or currency_of(job.country),
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_period=job.salary_period,
        max_hike_percent=job.max_hike_percent,
        max_notice_days=(job.profile or {}).get("max_notice_days"),
        ai_calls_enabled=job.ai_calls_enabled,
        candidate_country=_country_of(application.cv_parsed_data),
        needs_work_rights=job.needs_work_rights,
        sponsors_visa=job.sponsors_visa,
        min_match_percent=job.min_match_percent,
        job_closed=job.status == JobStatus.CLOSED,
        job_recruiting=job.status == JobStatus.OPEN and job.archived_at is None,
    )


def _country_of(parsed: dict[str, Any] | None) -> str | None:
    country = ((parsed or {}).get("country") or {}).get("value")
    return country if isinstance(country, str) else None


async def in_round_without_a_link(
    scope: Scope, job_id: UUID, invited: Select[tuple[UUID]]
) -> list[UUID]:
    """This opening's candidates in the telephonic round who were never sent
    an interview link, `invited` being the interviews feature's set. For an
    opening that is recruiting again: whoever got there while it was paused."""
    found = await repository.all_matching(
        scope,
        repository.of_job(job_id),
        repository.with_status(ApplicationStatus.TELEPHONIC_ROUND),
        repository.not_in(invited),
    )
    return [application.id for application in found]


def of_job(scope: Scope, job_id: UUID) -> Select[tuple[UUID]]:
    """This opening's applications, as a subquery, for the interviews feature
    to find the links a closed opening leaves behind."""
    return repository.ids_of_job(scope, job_id)


# Where an interview's result takes a candidate (D21), and what the log calls
# the move. Not audit-logged: no person decided it, like D23's move on a pass.
MOVED_BY_INTERVIEW = "application.moved_by_interview"


async def move_after_interview(
    db: AsyncSession, scope: Scope, application_id: UUID, *, passed: bool
) -> bool:
    """Shortlist the candidate, or reject them, **only
    from the telephonic round**: a candidate a person has moved since is
    theirs. Returns whether anything moved."""
    application = await repository.get_by_id(scope, application_id)
    if application is None or application.status != ApplicationStatus.TELEPHONIC_ROUND:
        return False
    application.status = ApplicationStatus.SHORTLISTED if passed else ApplicationStatus.REJECTED
    await db.flush()
    logger.info(
        "an interview moved a candidate",
        extra={
            "event": MOVED_BY_INTERVIEW,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "to": application.status,
        },
    )
    return True


class HrVerdict(StrEnum):
    """Where a person may move a candidate, as the API names it.

    A narrower thing than `ApplicationStatus`: these are the only values a
    person may set, and the rest are the pipeline's to write. The enum is what
    keeps `PUT /applications/{id}/decision` from being a way to put a row back
    into PROCESSING, and `_MOVES` below is what keeps each one to its step.
    """

    TELEPHONIC_ROUND = "TELEPHONIC_ROUND"
    # Shortlisted: the last step the product takes a candidate to.
    SHORTLISTED = "SHORTLISTED"
    REJECTED = "REJECTED"


# What each verdict is called in the trail. Never reword one in use: a rate of
# rejections is read by matching on it, and it is the number that says whether
# this product is throwing people away.
_DECISION_ACTIONS = {
    HrVerdict.TELEPHONIC_ROUND: MOVED_TO_TELEPHONIC_ROUND,
    HrVerdict.SHORTLISTED: SHORTLISTED,
    HrVerdict.REJECTED: REJECTED_BY_HR,
}

# Where each move may be made from (D23). The telephonic round and a rejection
# after the AI analysis are only for a REVIEW, a PASS has moved on by itself;
# a REJECT may only be moved on, as an override, which `decide` checks against
# the bar as it is now. Shortlisted from rejected is only an override of the AI
# interview, never the HR undoing their own rejection.
_MOVES = {
    HrVerdict.TELEPHONIC_ROUND: (ApplicationStatus.SCREENED,),
    HrVerdict.SHORTLISTED: (ApplicationStatus.TELEPHONIC_ROUND, ApplicationStatus.REJECTED),
    HrVerdict.REJECTED: (ApplicationStatus.SCREENED, ApplicationStatus.TELEPHONIC_ROUND),
}
_NOT_A_NEXT_STEP = "That is not a step this candidate can take from where they are."
_AI_REJECTED = (
    "The AI analysis already rejected this candidate. "
    "Move them to the telephonic round if you disagree."
)

_STALE = (
    "Someone else already updated this candidate. "
    "Reload to see where they are now, and decide again."
)


async def decide(
    db: AsyncSession,
    scope: Scope,
    ip: str,
    application_id: UUID,
    *,
    verdict: HrVerdict,
    expected_updated_at: datetime,
    rejected_by_call: bool = False,
) -> ApplicationDetail:
    """Record what a person decided about a candidate (T19.2).

    **The HR may overrule the AI** (2026-09-29): a CV the analysis rejected
    may be moved to the telephonic round, and a candidate the AI interview
    rejected (`rejected_by_call`, asked of that feature by the caller) may be
    shortlisted. Each is audit-logged as an override and stamped on the row.

    Raises `NotFoundError` for an application that is not the caller's, and
    `ConflictError` when the row has changed since the caller last read it.

    **The conflict check is the whole point.** The same HR may have this
    candidate open in two tabs, or on a laptop and a phone, and without it
    the second decision overwrites the first with nothing to show it happened.
    `updated_at` is the token rather than a version column: it already changes
    on every write to the row, including the worker's, so a caller whose copy
    predates a screening is stale in the way that matters.

    **The verdict goes in `status`, over whatever the pipeline last wrote.**
    That column carries both meanings (T10.1), which is why a retry has to
    refuse once a person has decided (T17.4). It is a real cost and it is not
    paid here: splitting the two needs a migration and touches the list, the
    table and the retry, and nothing in this story needs it. **The thing that
    would force it is wanting to re-screen a shortlisted candidate**, at which
    point the screening history is still intact and only the pipeline's own
    state was ever lost.

    **Not while the CV is still being screened.** Until the worker has read it
    there is no name, no screening and nothing on the page to decide from, a
    verdict then is a guess the HR did not mean to make. 409, and the page
    hides the buttons for the same reason.
    """
    application = await repository.get_by_id(scope, application_id)
    if application is None:
        raise NotFoundError("No such application.")

    if application.status in (ApplicationStatus.UPLOADED, ApplicationStatus.PROCESSING):
        raise ConflictError(_STILL_SCREENING, code="ALREADY_SCREENING")

    if application.updated_at != expected_updated_at:
        raise ConflictError(_STALE, code="STALE_APPLICATION")

    if application.status not in _MOVES[verdict]:
        raise ConflictError(_NOT_A_NEXT_STEP, code="NOT_A_NEXT_STEP")
    overriding = False
    if application.status == ApplicationStatus.REJECTED:
        if not rejected_by_call:
            raise ConflictError(_NOT_A_NEXT_STEP, code="NOT_A_NEXT_STEP")
        overriding = True
    if application.status == ApplicationStatus.SCREENED:
        standing = (await standings_of(scope, [application])).get(application.id)
        if standing is not None and standing.decision == ScreeningDecision.REJECT:
            if verdict != HrVerdict.TELEPHONIC_ROUND:
                raise ConflictError(_AI_REJECTED, code="AI_REJECTED")
            overriding = True

    application.status = ApplicationStatus(verdict.value)
    action = OVERRODE_AI if overriding else _DECISION_ACTIONS[verdict]
    if overriding:
        application.overridden_at = datetime.now(UTC)
    await audit_logs.record(
        db,
        action=action,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=application.id,
    )
    await db.flush()

    logger.info(
        "an HR decided about a candidate",
        extra={
            "event": action,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application.id),
            "decision": verdict,
        },
    )
    return await detail(scope, application_id)


@dataclass(frozen=True)
class Erased:
    """What an erasure request removed, in numbers rather than names."""

    applications: int
    files: int


async def erase_candidate(
    db: AsyncSession,
    scope: Scope,
    store: ObjectStore,
    ip: str,
    *,
    email: str | None,
    phone: str | None,
    also_forget: Callable[[list[UUID]], Awaitable[int]] | None = None,
) -> Erased:
    """Remove one person from the caller's pipeline, everywhere (T30.2).

    Every application of theirs goes, and `cv_screenings` follows by cascade,
    which matters because the screening quotes the CV verbatim as its evidence,
    so deleting the row without it would leave the candidate's own words behind.

    **The files go before the rows**, the same order the retention sweep uses
    and for the same reason: the two cannot be made atomic, so an interruption
    has to leave a row that still names a deleted object, found and finished by
    running this again, rather than a file with nothing pointing at it, which
    nothing would ever find and no erasure request could account for.

    **Answers the same whether anybody was found.** A count of zero is a real
    answer, and refusing with a 404 would turn this endpoint into a way to ask
    whether a given person has ever applied to this HR.

    Raises `UnprocessableError` when neither identifier is given: erasing "every
    application with no email" is not a request anyone means to make.
    """
    if not email and not phone:
        raise UnprocessableError("Give an email address or a phone number.")

    doomed = await repository.for_candidate(scope, email=email, phone=phone)
    return await _remove(db, scope, store, ip, doomed, also_forget)


async def delete_application(
    db: AsyncSession,
    scope: Scope,
    store: ObjectStore,
    ip: str,
    application_id: UUID,
    *,
    also_forget: Callable[[list[UUID]], Awaitable[int]] | None = None,
) -> Erased:
    """Delete one candidate from one opening, from the button on their page.

    The same removal as `erase_candidate`, files then rows, one audit entry,
    but for this application only: the HR is looking at one candidate, and a
    delete that also took the same person from other openings would surprise
    them. Erasing somebody everywhere is still `erase_candidate`.

    **Free plan and paid credits are not given back.** They are counters that
    only go up (`FreePlanUsage`, `plan_grants`), never counted from these rows,
    because the screening and the call were already done and paid for.

    Raises `NotFoundError` for an application that is not the caller's, and
    `ConflictError` while its CV is still being screened: the worker holding it
    would come back to a row that is gone.
    """
    application = await repository.get_by_id(scope, application_id)
    if application is None:
        raise NotFoundError("No such application.")
    if application.status in (ApplicationStatus.UPLOADED, ApplicationStatus.PROCESSING):
        raise ConflictError(_STILL_SCREENING_DELETE, code="STILL_SCREENING")
    return await _remove(db, scope, store, ip, [application], also_forget)


async def _remove(
    db: AsyncSession,
    scope: Scope,
    store: ObjectStore,
    ip: str,
    doomed: Sequence[Application],
    also_forget: Callable[[list[UUID]], Awaitable[int]] | None,
) -> Erased:
    """Delete these applications, their files first, leaving one nameless
    audit entry each. Shared by erasure and the delete button."""
    # What other features keep about these candidates in the bucket, deleted
    # before the rows that point at it go, the interviews' recordings (D21).
    # Handed in rather than imported, because those features import this one.
    files = await also_forget([application.id for application in doomed]) if also_forget else 0
    for application in doomed:
        if application.cv_storage_uri is not None:
            await store.delete(name=application.cv_storage_uri)
            files += 1

    # One entry per application, before the rows go: each carries the id and
    # nothing else, so the trail records what was removed without recording who
    # it was about, which is the only way a deletion record can itself survive.
    for application in doomed:
        await audit_logs.record(
            db,
            action=CANDIDATE_ERASED,
            hr_user_id=scope.hr_user_id,
            ip_address=ip,
            entity_type=ENTITY,
            entity_id=application.id,
        )

    removed = await repository.delete_by_ids(db, [application.id for application in doomed])

    logger.info(
        "a candidate was erased",
        extra={
            "event": CANDIDATE_ERASED,
            "hrUserId": str(scope.hr_user_id),
            # Counts, never the address: this line outlives the row it is about.
            "applications": removed,
            "files": files,
        },
    )
    return Erased(applications=removed, files=files)


@dataclass(frozen=True, slots=True)
class Uploads:
    """How many CVs the product has taken, for the owner (T41)."""

    total: int
    last_7_days: int
    last_30_days: int
    # Could not be screened, as things stand now.
    failed: int
    # One entry per day, oldest first, empty days included.
    per_day: list[tuple[date, int]]


async def uploads(db: AsyncSession, days: int) -> Uploads:
    """Counted across every HR, the owner's question, never an HR's."""
    total, last_7_days, last_30_days, failed = await repository.upload_counts(db)
    per_day = await repository.uploads_per_day(db, days)
    return Uploads(total, last_7_days, last_30_days, failed, per_day)


async def cvs_per_hr(db: AsyncSession, hr_user_ids: Collection[UUID]) -> dict[UUID, int]:
    """Each of these HRs' number of CVs, zero included. For the owner (T41)."""
    found = await repository.counts_per_owner(db, hr_user_ids)
    return {hr_user_id: found.get(hr_user_id, 0) for hr_user_id in hr_user_ids}


async def failure_reasons(db: AsyncSession, application_ids: Collection[UUID]) -> dict[UUID, str]:
    """Why each of these CVs failed, in the words the HR saw. For the owner (T42)."""
    return await repository.failure_reasons(db, application_ids) if application_ids else {}


@dataclass(frozen=True, slots=True)
class Attention:
    """What is waiting on the HR across every opening, for the overview."""

    to_review: int
    interviews_to_decide: int
    expired_interviews: int
    no_ai_call: int
    shortlisted: int
    unreadable: int


@dataclass(frozen=True)
class Totals:
    """Everything the HR has done here, for their profile."""

    openings: int
    open_openings: int
    cvs: int
    passed: int
    phone_screens: int
    shortlisted: int


async def totals(scope: Scope, *, attended: Select[tuple[UUID]]) -> Totals:
    """Lifetime counts, two queries: the openings, and every CV in one
    `count_each`. `attended` is the interview subquery of candidates who took
    their call, which `interviews` builds."""
    openings, open_openings = await jobs.own_counts(scope)
    counts = await repository.count_each(
        scope,
        {
            "cvs": Filters().criteria(scope),
            "passed": Filters(decision=Narrowing.PASS).criteria(scope),
            "phone_screens": [repository.named_by(attended)],
            "shortlisted": [repository.with_status(ApplicationStatus.SHORTLISTED)],
        },
    )
    return Totals(
        openings=openings,
        open_openings=open_openings,
        cvs=counts["cvs"],
        passed=counts["passed"],
        phone_screens=counts["phone_screens"],
        shortlisted=counts["shortlisted"],
    )


@dataclass(frozen=True, slots=True)
class Progress:
    """How far one batch of the caller's CVs has got, for the upload card."""

    total: int
    done: int


async def progress(scope: Scope, application_ids: Collection[UUID]) -> Progress:
    """How many of these CVs the worker has finished with, in one query.

    **Done is anything past PROCESSING**: screened, failed, or found not to be
    a CV. Ids that are not the caller's are not counted, rather than refused,
    so the answer says nothing about another HR's rows.
    """
    counts = await repository.count_each(
        scope,
        {
            "total": [],
            "done": [
                repository.without_status(ApplicationStatus.UPLOADED),
                repository.without_status(ApplicationStatus.PROCESSING),
            ],
        },
        repository.with_id_in(application_ids),
    )
    return Progress(total=counts["total"], done=counts["done"])


@dataclass(frozen=True, slots=True)
class InterviewSets:
    """The interview subqueries the overview's piles are made of, which
    `interviews` builds and this feature cannot import: the UNSURE calls, the
    expired links, and everyone ever sent one."""

    unsure: Select[tuple[UUID]]
    expired: Select[tuple[UUID]]
    invited: Select[tuple[UUID]]


def _pile(pile: AttentionPile, sets: InterviewSets) -> Filters:
    """What one overview pile is, as the candidates list's filters: only
    openings still in use, since a closed or archived opening's candidates
    wait on nobody, and not the ones the HR marked done in it."""
    match pile:
        case AttentionPile.TO_REVIEW:
            filters = Filters(decision=Narrowing.REVIEW, status=ApplicationStatus.SCREENED)
        case AttentionPile.INTERVIEW_TO_DECIDE:
            filters = Filters(interviewed=sets.unsure)
        case AttentionPile.EXPIRED_INTERVIEW:
            filters = Filters(interviewed=sets.expired)
        case AttentionPile.NO_AI_CALL:
            filters = Filters(never_invited=sets.invited)
        case AttentionPile.SHORTLISTED:
            filters = Filters(status=ApplicationStatus.SHORTLISTED)
        case AttentionPile.UNREADABLE:
            filters = Filters(status=ApplicationStatus.FAILED)
    return replace(filters, active=True, undone=pile)


async def attention(scope: Scope, sets: InterviewSets) -> Attention:
    """Counted in the database, one scoped count each, for the reason `stats`
    is."""

    async def counted(pile: AttentionPile) -> int:
        return await repository.count_matching(scope, *_pile(pile, sets).criteria(scope))

    return Attention(
        to_review=await counted(AttentionPile.TO_REVIEW),
        interviews_to_decide=await counted(AttentionPile.INTERVIEW_TO_DECIDE),
        expired_interviews=await counted(AttentionPile.EXPIRED_INTERVIEW),
        no_ai_call=await counted(AttentionPile.NO_AI_CALL),
        shortlisted=await counted(AttentionPile.SHORTLISTED),
        unreadable=await counted(AttentionPile.UNREADABLE),
    )


async def mark_done(scope: Scope, pile: AttentionPile, sets: InterviewSets) -> int:
    """The HR has dealt with this pile (2026-10-05): every candidate in it now
    is left out of its count, until they move into another pile. Not the
    candidates' own state, which stays as it is, so nobody is moved on or
    rejected by it."""
    marked = await repository.mark_done(scope, pile, *_pile(pile, sets).criteria(scope))
    logger.info(
        "attention pile marked done",
        extra={"hrUserId": str(scope.hr_user_id), "pile": pile.value, "count": marked},
    )
    return marked
