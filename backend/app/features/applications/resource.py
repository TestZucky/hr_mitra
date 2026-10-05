"""The HTTP contract for applications: what comes back from a bulk CV upload."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.features.applications.model import Application
from app.features.applications.questions import QuestionCategory
from app.features.applications.service import (
    Accepted,
    ApplicationDetail,
    Attention,
    CandidatePage,
    Erased,
    HrVerdict,
    Progress,
    Rejected,
    Stats,
    Totals,
)
from app.features.auth.resource import MAX_EMAIL_LENGTH
from app.features.cv_screenings.service import Standing

# A page nobody asked to size. Twenty fills a screen and matches `GET /jobs`;
# the ceiling is what stops `?limit=100000` from being a way to ask the
# database for every CV at once. A hundred is also one bulk upload, so a screen
# that has just sent a batch can ask for it in one page.
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

# Long enough for a full name or a compound skill, short enough that the term
# is not itself a payload. `ILIKE` on a thousand-character pattern is work
# somebody can ask for over and over.
MAX_SEARCH_LENGTH = 80


class SortOrder(StrEnum):
    """Which end of the list to start from.

    Two, and both are the upload order: `id` is a uuid7, so it already sorts by
    the moment the row was made and the cursor pages on the same column.
    **Sorting by a name or a decision is deliberately not here**, it needs a
    cursor of that column *and* the id to break ties, and nothing has asked for
    one (T20.1). Adding it later is a wider cursor, not a different endpoint.
    """

    NEWEST = "newest"
    OLDEST = "oldest"


class AcceptedCv(BaseModel):
    """One file that became an application.

    `status` travels with the id because it is what the HR is shown next to the
    file, and because it is the field that then changes on its own: UPLOADED
    here, PROCESSING while the worker has it, SCREENED or FAILED afterwards
    (T14.2 is what a client reads those from).
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    # Where the file was in the request. What a client matches the answer back
    # to the file it picked, two files dragged from two folders can share a
    # name, and then the name identifies neither.
    index: int
    file_name: str
    application_id: UUID
    status: str

    @classmethod
    def of(cls, accepted: Accepted) -> "AcceptedCv":
        return cls(
            index=accepted.index,
            file_name=accepted.application.cv_file_name,
            application_id=accepted.application.id,
            status=accepted.application.status,
        )


class RejectedCv(BaseModel):
    """One file that was not taken, and why.

    `code` is what a client branches on and `message` is what it shows. Both,
    rather than one of them: the same refusal has to be actionable to a person
    and machine-readable to the screen that groups them.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    index: int
    file_name: str
    code: str
    message: str

    @classmethod
    def of(cls, rejected: Rejected) -> "RejectedCv":
        return cls(
            index=rejected.index,
            file_name=rejected.file_name,
            code=rejected.code,
            message=rejected.message,
        )


class UploadResult(BaseModel):
    """What became of every file in the batch.

    Two lists rather than one with a flag on each entry: the screen that shows
    this has two jobs, start watching what is being screened, and tell the HR
    what to send again, and they read different fields.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    accepted: list[AcceptedCv]
    rejected: list[RejectedCv]

    @classmethod
    def of(cls, accepted: list[Accepted], rejected: list[Rejected]) -> "UploadResult":
        return cls(
            accepted=[AcceptedCv.of(item) for item in accepted],
            rejected=[RejectedCv.of(item) for item in rejected],
        )


class ApplicationSummary(BaseModel):
    """One CV as a row in a list.

    Built from the model by hand rather than from its columns, like every other
    response here: that is what keeps a column rename from becoming an API
    change, and what stops a column added later from publishing itself.

    **`cv_parsed_text` and `cv_parsed_data` are deliberately not here.** The
    whole CV as text is the largest thing on the row and this is the endpoint a
    screen polls every few seconds while a batch is being screened (T14.4),
    sending a hundred CVs' worth of text on each poll is the shape that works
    until somebody uploads a real folder. The detail page (T19) is where the
    parsed data belongs. `cv_storage_uri` is absent for the same reason it is
    absent from a job: the bucket's layout is ours.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    # What the HR called the file, which is how they recognise a row before
    # anything has been parsed out of it.
    cv_file_name: str
    status: str
    # Why it is FAILED or NOT_A_CV, written for the HR to read. Null at every
    # other status.
    failure_reason: str | None

    # Filled by T16 from the CV itself, so null here means not parsed yet or not
    # found in the file. They are on the list rather than only on the detail
    # page because this *is* the candidate table (T14.4), a row nobody can put
    # a name to is not one an HR can work with.
    candidate_name: str | None
    candidate_email: str | None
    candidate_phone_number: str | None

    # The latest screening's verdict against the opening's bar (D23), PASS,
    # REJECT or REVIEW, or null when nothing has screened this CV yet. The
    # evidence behind it is not here: a list shows the verdict, and what matched
    # or was missing is the detail page's (T19) and T14.5's.
    decision: str | None
    # The sentence behind that verdict, so the list explains itself: a REJECT at
    # 62% or a REVIEW under the bar reads as a bug without it. One sentence,
    # which is what keeps it on a list polled every few seconds.
    reason: str | None
    # That screening's match % (T39.1, D17), or null when there is no
    # screening or it predates T39.
    match_percent: int | None

    @classmethod
    def of(cls, application: Application, standing: Standing | None) -> "ApplicationSummary":
        return cls(
            id=application.id,
            cv_file_name=application.cv_file_name,
            status=application.status,
            failure_reason=application.failure_reason,
            candidate_name=application.candidate_name,
            candidate_email=application.candidate_email,
            candidate_phone_number=application.candidate_phone_number,
            decision=standing.decision if standing else None,
            reason=standing.reason if standing else None,
            match_percent=standing.screening.match_percent if standing else None,
        )


class ApplicationPage(BaseModel):
    """One page of applications, and how to ask for the next.

    `nextCursor` is null on the last page, which is the only thing a client
    needs to know to stop, no total, because counting every CV of every
    opening to render twenty is work nobody reads.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    items: list[ApplicationSummary]
    next_cursor: UUID | None


class TotalsResponse(BaseModel):
    """Everything the HR has done here, for their profile (2026-10-03)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    openings: int
    open_openings: int
    cvs: int
    # Screened as a PASS against their opening's bar, or moved on since.
    passed: int
    # Candidates who took their AI phone screen.
    phone_screens: int
    shortlisted: int

    @classmethod
    def of(cls, totals: Totals) -> "TotalsResponse":
        return cls(
            openings=totals.openings,
            open_openings=totals.open_openings,
            cvs=totals.cvs,
            passed=totals.passed,
            phone_screens=totals.phone_screens,
            shortlisted=totals.shortlisted,
        )


class ProgressResponse(BaseModel):
    """How far one batch of CVs has got: `done` of `total` past screening."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    total: int
    done: int

    @classmethod
    def of(cls, progress: Progress) -> "ProgressResponse":
        return cls(total=progress.total, done=progress.done)


class AttentionCounts(BaseModel):
    """What is waiting on the HR across every opening, for the overview, each
    the size of the candidate list the same filter gives."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    to_review: int
    interviews_to_decide: int
    expired_interviews: int
    no_ai_call: int
    shortlisted: int
    unreadable: int

    @classmethod
    def of(cls, attention: Attention) -> "AttentionCounts":
        return cls(
            to_review=attention.to_review,
            interviews_to_decide=attention.interviews_to_decide,
            expired_interviews=attention.expired_interviews,
            no_ai_call=attention.no_ai_call,
            shortlisted=attention.shortlisted,
            unreadable=attention.unreadable,
        )


class ApplicationStats(BaseModel):
    """How one opening's CVs are doing, over the whole opening.

    **Not over the page.** These were counted in the browser from one page of a
    hundred (T14.4), which held only because the free allowance is a quarter of
    that, a screen showing twenty rows and a total of four hundred was a
    contradiction waiting for the first HR with a real pipeline.

    `pending` is every CV without a decision, waiting, being read, or one that
    could not be read. One number because the question it answers is "how many
    do I still have no answer for", and the rows below say which is which.

    The rest follow a candidate through the telephonic round (D21):
    `invited` is `attended` + `waiting` + `notAttended`; the `call*` counts are
    the latest completed call's score, and `shortlisted` is where it ends.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    total: int
    passed: int
    review: int
    rejected: int
    pending: int
    invited: int
    attended: int
    waiting: int
    not_attended: int
    call_passed: int
    call_unsure: int
    call_failed: int
    shortlisted: int
    # The AI phone screens this opening has used.
    ai_calls_used: int

    @classmethod
    def of(cls, stats: Stats, ai_calls_used: int) -> "ApplicationStats":
        return cls(
            total=stats.total,
            passed=stats.passed,
            review=stats.review,
            rejected=stats.rejected,
            pending=stats.pending,
            invited=stats.invited,
            attended=stats.attended,
            waiting=stats.waiting,
            not_attended=stats.not_attended,
            call_passed=stats.call_passed,
            call_unsure=stats.call_unsure,
            call_failed=stats.call_failed,
            shortlisted=stats.shortlisted,
            ai_calls_used=ai_calls_used,
        )


class ScreenedRequirement(BaseModel):
    """One requirement the engine looked at, and the words behind it.

    `{label, evidence}`, which is what `cv_screenings` stores (T17.3) and what
    the card renders (T14.5). `evidence` is null for a missing or uncertain
    item, a matched one always has it, because without evidence an item is
    uncertain and not matched (T17.2).
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    label: str
    evidence: str | None


class ScreeningResponse(BaseModel):
    """One run of the screening engine, as the page reads it.

    **The % is arithmetic, not a judgement** (D17): worked out from the lists
    beside it, by weights anyone can check. **The decision is the % against
    the opening's bar** (D23), at or above it PASS, a few points under it
    REVIEW, further under REJECT, except where a hard rule failed, which is
    REJECT at any %. It is worked out as the page is read, so it follows the
    bar, and `reason` is the sentence for the decision shown.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    decision: str
    matched_requirements: list[ScreenedRequirement]
    missing_requirements: list[ScreenedRequirement]
    uncertain_requirements: list[ScreenedRequirement]
    reason: str
    match_percent: int | None
    # The score part by part, weights, points, items and flags (2026-10-02,
    # `cv_screenings.rubric`): `match_percent` is its total. Null for a run
    # with nothing to score and every run before it.
    score_breakdown: dict[str, Any] | None
    # Null when no model ran, the rules settled it, or nothing could be read
    # (T17.3). A screening nobody can attribute to a prompt is one nobody can
    # improve on, so both travel with it.
    model_name: str | None
    prompt_version: str | None
    created_at: datetime

    @classmethod
    def of(cls, standing: Standing) -> "ScreeningResponse":
        screening = standing.screening
        return cls(
            id=screening.id,
            decision=standing.decision,
            matched_requirements=_items(screening.matched_requirements),
            missing_requirements=_items(screening.missing_requirements),
            uncertain_requirements=_items(screening.uncertain_requirements),
            reason=standing.reason,
            match_percent=screening.match_percent,
            score_breakdown=screening.score_breakdown,
            model_name=screening.model_name,
            prompt_version=screening.prompt_version,
            created_at=screening.created_at,
        )


def _items(stored: list[dict[str, Any]]) -> list[ScreenedRequirement]:
    """What is in the column, as the contract. Built by hand rather than
    validated wholesale: the column is JSONB written by an earlier release, and
    a row missing a key should cost a field rather than the page."""
    return [
        ScreenedRequirement(
            label=str(item.get("label", "")),
            evidence=item.get("evidence") if isinstance(item.get("evidence"), str) else None,
        )
        for item in stored
        if isinstance(item, dict)
    ]


class ParsedCandidate(BaseModel):
    """What the CV said about the candidate, for the profile card.

    Values only. The evidence each was taken from is on the row
    (`cv_parsed_data`, T16.1) and is what makes a wrong answer checkable, but
    the profile shows facts, and the place evidence earns its keep on screen is
    beside a screening decision (T14.5).
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    current_role: str | None
    location: str | None
    total_experience_years: float | None
    skills: list[str]

    @classmethod
    def of(cls, parsed: dict[str, Any] | None) -> "ParsedCandidate":
        data = parsed or {}
        experience = data.get("total_experience")
        return cls(
            current_role=_value(data.get("current_role")),
            location=_value(data.get("location")),
            total_experience_years=(
                float(experience["years"])
                if isinstance(experience, dict) and isinstance(experience.get("years"), int | float)
                else None
            ),
            skills=[
                value for value in (_value(item) for item in data.get("skills", []) or []) if value
            ],
        )


def _value(detail: Any) -> str | None:
    return detail.get("value") if isinstance(detail, dict) else None


class PrescreenQuestion(BaseModel):
    """One question for a first call, and which part of it it belongs to."""

    category: QuestionCategory
    text: str


def _questions(stored: list[dict[str, str]] | None) -> list[PrescreenQuestion] | None:
    """By hand, like the rest of this JSONB: a stored item that is not one
    costs that item, not the page."""
    if stored is None:
        return None
    return [
        PrescreenQuestion(category=QuestionCategory(item["category"]), text=item["text"])
        for item in stored
        if isinstance(item, dict)
        and item.get("category") in QuestionCategory.__members__
        and isinstance(item.get("text"), str)
    ]


class JobBrief(BaseModel):
    """Enough of the opening to say what this candidate applied for.

    Here because `GET /applications/{id}` has no job in its path: without it a
    page reached by that address cannot render a breadcrumb or link back, and
    would need a second request to find out what the CV was even sent to.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    title: str


class CandidateSummary(ApplicationSummary):
    """A row of the list across openings (T37): a candidate, and the opening
    they are in, null for a CV that matched none (T35.1)."""

    job: JobBrief | None


class CandidatePageResponse(BaseModel):
    """One page of every candidate of the caller's, and how to ask for the next.
    No total, for the reason an opening's page has none."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    items: list[CandidateSummary]
    next_cursor: UUID | None

    @classmethod
    def of(cls, page: CandidatePage) -> "CandidatePageResponse":
        items = []
        for application in page.applications:
            job = page.openings.get(application.job_id) if application.job_id else None
            summary = ApplicationSummary.of(application, page.screenings.get(application.id))
            items.append(
                CandidateSummary(
                    **summary.model_dump(),
                    job=JobBrief(id=job.id, title=job.title) if job else None,
                )
            )
        return cls(items=items, next_cursor=page.next_cursor)


class ApplicationDetailResponse(BaseModel):
    """One CV, everything a person needs to decide about it.

    **The CV file is not here.** A signed URL lasts fifteen minutes
    (`DOWNLOAD_URL_TTL`) and a page can sit open far longer than that, so one
    minted at page load is a download button that silently stops working.
    `GET /applications/{id}/cv` mints one when the HR asks for it, and records
    that they did, which is the same shape a job description download has
    (T09.2c) and matters more here, because a CV is the personal data.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    # Null for a CV uploaded from the jobs list that matched no opening (T35.1).
    job: JobBrief | None
    cv_file_name: str
    status: str
    failure_reason: str | None
    # When the HR moved this candidate on against the AI's rejection, if ever.
    overridden_at: datetime | None

    # **The token a decision is made against** (T19.2). The same HR may have
    # this candidate open in two tabs; sending back what they last saw is what
    # lets the second one be told rather than silently winning.
    updated_at: datetime

    candidate_name: str | None
    candidate_email: str | None
    candidate_phone_number: str | None
    candidate: ParsedCandidate

    # The decision that stands, and every one before it. Null and empty for a
    # CV nothing has screened yet, which is a real state and not an error.
    screening: ScreeningResponse | None
    history: list[ScreeningResponse]

    # Questions for a first call with this candidate, or null until the HR has
    # asked for them (`POST /applications/{id}/prescreen-questions`).
    prescreen_questions: list[PrescreenQuestion] | None

    @classmethod
    def of(cls, detail: ApplicationDetail) -> "ApplicationDetailResponse":
        application = detail.application
        screenings = [ScreeningResponse.of(item) for item in detail.screenings]
        return cls(
            id=application.id,
            job=JobBrief(id=detail.job.id, title=detail.job.title) if detail.job else None,
            cv_file_name=application.cv_file_name,
            status=application.status,
            failure_reason=application.failure_reason,
            overridden_at=application.overridden_at,
            updated_at=application.updated_at,
            candidate_name=application.candidate_name,
            candidate_email=application.candidate_email,
            candidate_phone_number=application.candidate_phone_number,
            candidate=ParsedCandidate.of(application.cv_parsed_data),
            screening=screenings[0] if screenings else None,
            # Everything, newest first, including the one above, so a client
            # rendering a timeline does not have to splice two fields together.
            history=screenings,
            prescreen_questions=_questions(application.prescreen_questions),
        )


class CvDownload(BaseModel):
    """Where to fetch a CV from, and what to save it as.

    The URL rather than the bytes, for the reason a job description is the
    same (T09.2c): it is signed and short-lived, so the file comes straight
    from storage instead of through this instance.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    url: str
    file_name: str


class HrDecision(BaseModel):
    """What the HR decided about this candidate, and what they were looking at.

    `expectedUpdatedAt` is the `updatedAt` from the copy they read. Sending it
    is not ceremony: the same person may have the candidate open in two tabs,
    and without it the second decision overwrites the first with no sign that
    anything happened.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    decision: HrVerdict
    expected_updated_at: datetime


# Long enough for any international number with spaces or punctuation in it,
# short enough that nothing else fits. Its own constant rather than `jobs`',
# which is about labels on a screen and means something different.
MAX_PHONE_LENGTH = 32


class CandidateErasure(BaseModel):
    """Who to remove, by the identifier an erasure request arrives with.

    **Either one, and at least one**, the service refuses a request with
    neither rather than reading it as "every application with no address".
    Both are matched exactly; nothing in this product normalises a phone
    number, so the address is the identifier that reliably finds somebody.

    A body rather than a query string, deliberately: a candidate's address is
    personal data, and a URL is the one part of a request that ends up in an
    access log, a proxy's history and a browser's.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    email: str | None = Field(default=None, min_length=1, max_length=MAX_EMAIL_LENGTH)
    phone_number: str | None = Field(default=None, min_length=1, max_length=MAX_PHONE_LENGTH)


class ErasureResult(BaseModel):
    """What was removed, counted rather than named."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    applications: int
    files: int

    @classmethod
    def of(cls, erased: Erased) -> "ErasureResult":
        return cls(applications=erased.applications, files=erased.files)
