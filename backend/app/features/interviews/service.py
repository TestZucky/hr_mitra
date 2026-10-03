"""The candidate's spoken interview (D21): the link, the call, the score.

**The link.** A candidate who reaches the telephonic round (D23) is sent one by
email, made here from 32 random bytes and stored only as a hash. It lasts until
an interview is **completed**, or `interview_link_days`; "not a good time", a
dropped connection or a closed tab leave it working, and the next attempt
starts again from the first question.

**The call** is between the candidate's browser and OpenAI (`app/core/voice.py`)
and nothing of ours is in it. What this module does is mint the session,
questions frozen, instructions and tools set here, and take the recording
afterwards.

**The score** is made on the worker from the candidate's own voice,
transcribed here, never from anything the browser sends as text; one model
call marks the answers, and `assessment.result_of` decides. A clear pass is
shortlisted, a clear fail is rejected, and the rest is left for
the HR, who is emailed the result every time.
"""

import hashlib
import logging
import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import Select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import Settings
from app.core.errors import ConflictError, ForbiddenError, NotFoundError, UnprocessableError
from app.core.llm import LlmClient, load_prompt
from app.core.mailer import Mailer, MailerError
from app.core.ownership import Scope
from app.core.queue import TryLater
from app.core.storage import ObjectNotFound, ObjectStore
from app.core.voice import VoiceClient
from app.features.applications import service as applications
from app.features.audit_logs import service as audit_logs
from app.features.hr_users import service as hr_users
from app.features.hr_users.service import Usage
from app.features.interviews import assessment, repository, script
from app.features.interviews.hearing import candidate_lines, ended_because, off_topic_count
from app.features.interviews.model import (
    HeardState,
    Interview,
    InterviewResult,
    InterviewStatus,
)
from app.features.interviews.rate_limit import INTERVIEW_RESEND, INTERVIEW_START

logger = logging.getLogger(__name__)

# The page a link opens, on the frontend.
LINK_PATH = "/interview/{token}"
CANDIDATE_PAGE_PATH = "/applications/{application_id}"

# What each event is called in the trail and the log. Never reword one in use.
INVITED = "interview.invited"
RESENT = "interview.resent"
STARTED = "interview.started"
HEARD = "interview.heard"
COMPLETED = "interview.completed"
COMPLETED_UNSENT = "interview.completed_unsent"
SCORED = "interview.scored"
UNSCORED = "interview.unscored"
RECORDING_PLAYED = "interview.recording_played"
PHOTO_TAKEN = "interview.photo_taken"
PHOTO_VIEWED = "interview.photo_viewed"
CANCELLED_ON_CLOSE = "interview.cancelled_on_close"
CANCELLED_BY_DECISION = "interview.cancelled_by_decision"
QUESTIONS_RETIRED = "interview.questions_retired"
CALL_GIVEN_BACK = "interview.call_given_back"
ENTITY = "interview"

# Enough for a bad connection or two (2026-10-01, was five); past this a link
# is somebody leaning on it, or hearing the questions to come back with
# rehearsed answers, and each attempt costs a session. The HR can resend.
MAX_ATTEMPTS = 3

# Two files of at most ten minutes at a voice bitrate are about two megabytes
# each. This leaves room for a browser that records less efficiently
# and refuses anything that is not a recording.
MAX_RECORDING_BYTES = 15 * 1024 * 1024
RECORDING_TYPES = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a"}

# How long after a start the page may open its call: the moment it takes a
# browser to ask for the microphone and make its offer, with room for a slow one.
CALL_OPEN_WINDOW = timedelta(minutes=2)

# The candidate's page, per address: asking what a link is, and starting one.
LOOKUP_PER_IP = 60
START_PER_IP = 20
# Sending the finished call. One per completed interview, and a few more for a
# connection that dropped mid-upload; past this it is somebody filling a disk.
RECORDING_PER_IP = 20
PUBLIC_WINDOW = timedelta(hours=1)

# Camera photos during a call (2026-09-29): at the start, somewhere in the
# middle, and at the end. **The camera is required** (2026-09-29): the first
# photo is what lets the call open (`open_call`). Small on purpose, 320 pixels
# wide, about 10 KB: enough to know a face, not worth a candidate's data.
PHOTOS_PER_ATTEMPT = 3
MAX_PHOTO_BYTES = 100 * 1024
PHOTO_TYPE = "image/jpeg"
PHOTO_FOLDER = "interview-photos"
PHOTO_PER_IP = 60
# Past the call's own length: connecting, the goodbye, and a slow send.
PHOTO_GRACE = timedelta(minutes=3)

_NO_LINK = "This interview link is not valid."
_USED = "This interview has already been completed. Thank you."
_EXPIRED = "This interview link has expired."
_REPLACED = "This interview link was replaced by a newer one. Please use the latest email."
_TOO_MANY = "This link has been started too many times. Please contact the hiring team."
_NOT_STARTED = "Start the interview before sending a recording."
_NO_CALL = "Photos are taken during the interview, once it has started."
_CAMERA_REQUIRED = "The interview needs your camera. Allow it in your browser, then start again."
_PHOTOS_TAKEN = "This call already has its photos."
_START_FIRST = "Start the interview again to connect."
_ALREADY_CONNECTED = "This attempt is already connected. Start the interview again to reconnect."
_ROLE_FILLED = (
    "This role has been filled, so this interview is no longer needed. Thank you for your interest."
)
_PAUSED = "Hiring for this role is paused for now. Please try this link again later."
_NO_LONGER_NEEDED = "This interview is no longer needed. Thank you for your interest."
_NOT_RECRUITING = "This opening is not taking candidates right now. Resume it to send a link."
_NOT_IN_ROUND = "Only a candidate in the telephonic round can be sent an interview."
_NO_EMAIL = "This candidate has no email address, so no interview link can be sent."
_CALL_LIMIT = (
    "You've used all {allowance} AI phone screens the free plan includes. "
    "Call this candidate yourself, then move them on or reject them."
)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _expired(interview: Interview) -> bool:
    return interview.status == InterviewStatus.INVITED and interview.expires_at <= _now()


def state_of(interview: Interview) -> str:
    """INVITED, COMPLETED, CANCELLED, or EXPIRED, which is INVITED past its
    date and is worked out rather than written."""
    return "EXPIRED" if _expired(interview) else interview.status


# What the candidate's page says in place of a link's own state, when the
# opening is why it cannot be used.
ROLE_FILLED = "ROLE_FILLED"
PAUSED = "PAUSED"
NO_LONGER_NEEDED = "NO_LONGER_NEEDED"

# How long a started call may still be under way: the moment to connect, the
# call's own limit, and room to upload the recording. Closing an opening
# leaves such a link alone, so the call the HR already paid for is kept.
UPLOAD_GRACE = timedelta(minutes=5)


def _public_state(interview: Interview, subject: applications.InterviewSubject) -> str:
    """The link's state as the candidate is told it. **A closed opening wins**
    over a working or cancelled link: closing cancels them, and "replaced"
    would send the candidate looking for an email that never comes. A paused
    or archived one only covers a link that still works, which it leaves
    alone, so resuming brings it back until its own date. A candidate the HR
    has decided about is told the call is not needed, and never why."""
    state = state_of(interview)
    if subject.job_closed and state in (InterviewStatus.INVITED, InterviewStatus.CANCELLED):
        return ROLE_FILLED
    if not subject.in_telephonic_round and state in (
        InterviewStatus.INVITED,
        InterviewStatus.CANCELLED,
    ):
        return NO_LONGER_NEEDED
    if not subject.job_recruiting and state == InterviewStatus.INVITED:
        return PAUSED
    return state


class Narrowing(StrEnum):
    """What a candidate list may be narrowed to on the interview: a call scored
    UNSURE that waits for the HR, a link that ran out unused, or no link ever
    sent, most often because the free plan's AI phone screens ran out."""

    UNSURE = "UNSURE"
    EXPIRED = "EXPIRED"
    NO_LINK = "NO_LINK"


def narrowed_to(scope: Scope, narrowing: Narrowing) -> Select[tuple[UUID]]:
    """The applications at this point of the interview, as a subquery for
    `applications` to filter and count its own list with. Not NO_LINK, which
    is the candidates *outside* a set: see `ever_invited`."""
    if narrowing is Narrowing.UNSURE:
        return repository.unsure_undecided(scope)
    if narrowing is Narrowing.EXPIRED:
        return repository.expired_unused(scope, _now())
    raise ValueError(f"{narrowing} names no interviews; use ever_invited")


def ever_invited(scope: Scope) -> Select[tuple[UUID]]:
    """The applications ever sent a link, as a subquery. A candidate in the
    telephonic round outside it got no AI call (NO_LINK)."""
    return repository.invited(scope)


async def calls_used_for(scope: Scope, job_id: UUID) -> int:
    """The AI phone screens this opening has used, for its call limit
    (2026-10-02): every link sent for its candidates, less the ones that gave
    their screen back unused."""
    return await repository.charged_among(scope, applications.of_job(scope, job_id))


def calls_of(scope: Scope) -> applications.Calls:
    """The telephonic round's sets, as subqueries for an opening's funnel."""
    return applications.Calls(
        invited=repository.invited(scope),
        attended=repository.attended(scope),
        still_open=repository.still_open(scope, _now()),
        passed=repository.last_call_scored(scope, InterviewResult.PASS),
        unsure=repository.last_call_scored(scope, InterviewResult.UNSURE),
        failed=repository.last_call_scored(scope, InterviewResult.FAIL),
    )


def _first_name(full_name: str | None) -> str | None:
    return full_name.split()[0] if full_name and full_name.split() else None


# --- The invite ---------------------------------------------------------------


async def _technical_questions(
    scope: Scope, llm: LlmClient, application_id: UUID, previous: Interview | None
) -> tuple[list[str], list[str]]:
    """The call's technical questions, and the ones it must never ask, which
    the new link keeps for its own restarts.

    The last link's again, when it had a full set **and no call was ever
    started on it**, so a resend for a lost email costs no model call and asks
    what the first would have. Once a candidate may have heard them, new ones
    are written avoiding every one an earlier link or attempt asked
    (2026-10-01): otherwise hanging up and asking the HR for a new link would
    bring back the same questions, rehearsed.

    **Before the free plan's claim**, never after: the claim holds the HR's
    row until the transaction ends, and a model call is seconds."""
    retired = list(previous.retired_questions or []) if previous is not None else []
    if previous is not None:
        asked = script.technical_of(previous.questions)
        if previous.attempts == 0 and len(asked) >= script.TECHNICAL_QUESTIONS:
            return asked, retired
        if previous.attempts > 0:
            retired = [*retired, *asked]
    written = await applications.interview_questions(
        scope, llm, application_id, script.TECHNICAL_QUESTIONS, asked=retired
    )
    return written, retired


async def invite_if_due(
    db: AsyncSession,
    scope: Scope,
    mailer: Mailer,
    llm: LlmClient,
    settings: Settings,
    application_id: UUID,
) -> Interview | None:
    """Send this candidate their link if they are in the telephonic round and
    have none yet. **Safe to call twice**, from the worker after a screening,
    from a queued task after the HR moves them, and again on a redelivery, the
    second finds the first link and does nothing."""
    subject = await applications.interview_subject(db, scope, application_id)
    if subject is None or not subject.in_telephonic_round or not subject.candidate_email:
        return None
    if not subject.job_recruiting:
        # A closed, paused or archived opening is not interviewing. Nothing is
        # claimed; the HR can send the link from the candidate page later.
        logger.info(
            "no interview link: the opening is not recruiting",
            extra={
                "event": "interview.not_recruiting",
                "hrUserId": str(scope.hr_user_id),
                "applicationId": str(application_id),
            },
        )
        return None
    if await repository.live_for(scope, application_id) is not None:
        return None
    if not await _opening_allows_a_call(scope, subject, application_id):
        return None
    # Looked at before the questions are written, so an HR past the free plan
    # costs no model call per candidate; the claim below is what holds.
    room = await hr_users.used(db, scope.hr_user_id, Usage.AI_CALLS) < (
        settings.free_interview_allowance
    )
    technical, retired = (
        await _technical_questions(
            scope, llm, application_id, await repository.latest_for(scope, application_id)
        )
        if room
        else ([], [])
    )
    if not room or not await hr_users.claim(
        db, scope.hr_user_id, Usage.AI_CALLS, 1, settings.free_interview_allowance
    ):
        # Not an error: the candidate is in the telephonic round either way,
        # and the candidate page tells the HR to call them.
        logger.info(
            "no interview link: the free plan's calls are used",
            extra={
                "event": "interview.allowance_used",
                "hrUserId": str(scope.hr_user_id),
                "applicationId": str(application_id),
            },
        )
        return None
    interview = await _create_and_send(db, scope, mailer, settings, subject, technical, retired)
    await audit_logs.record(
        db,
        action=INVITED,
        hr_user_id=scope.hr_user_id,
        ip_address=None,
        entity_type=ENTITY,
        entity_id=interview.id,
    )
    return interview


async def _opening_allows_a_call(
    scope: Scope, subject: applications.InterviewSubject, application_id: UUID
) -> bool:
    """Whether this opening sends AI phone screens on its own (2026-10-02):
    switched on, and under its call limit if it has one. Only the automatic
    link: the HR sending one from the candidate page is their own choice.

    **A soft limit**: two candidates of one opening invited at the same moment
    can take it one past. The free plan's claim is the hard limit, and an
    opening's limit is the HR's own budget, not a promise to anybody else."""
    reason = None
    if not subject.ai_calls_enabled:
        reason = "interview.calls_off"
    elif subject.ai_call_limit is not None and (
        await calls_used_for(scope, subject.job_id) >= subject.ai_call_limit
    ):
        reason = "interview.opening_limit_reached"
    if reason is None:
        return True
    # Not an error: the candidate waits in the telephonic round, and the
    # candidate page tells the HR to call them or send the link themselves.
    logger.info(
        "no interview link: the opening sends no more AI calls",
        extra={
            "event": reason,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application_id),
        },
    )
    return False


async def resend(
    db: AsyncSession,
    scope: Scope,
    client: Redis,
    mailer: Mailer,
    llm: LlmClient,
    settings: Settings,
    ip: str,
    application_id: UUID,
) -> Interview:
    """A new link for this candidate, from the HR, the old one stops working.
    For an email that never arrived, or a link that ran out.

    **Replacing a link nobody has opened a call on is free**; anything else
    is a new AI phone screen and comes out of the allowance. Cancelling a link
    used to take it out of the count, so a started call could be resent into a
    fresh one for ever. Rate limited too, since every resend is an email.
    """
    await rate_limit.guard(client, INTERVIEW_RESEND, hr_user_id=scope.hr_user_id, ip=ip)
    subject = await applications.interview_subject(db, scope, application_id)
    if subject is None:
        raise NotFoundError("No such application.")
    if not subject.in_telephonic_round:
        raise ConflictError(_NOT_IN_ROUND, code="NOT_IN_TELEPHONIC_ROUND")
    if not subject.candidate_email:
        raise ConflictError(_NO_EMAIL, code="NO_CANDIDATE_EMAIL")
    if not subject.job_recruiting:
        raise ConflictError(_NOT_RECRUITING, code="JOB_NOT_RECRUITING")

    live = await repository.live_for(scope, application_id)
    # Still holding the screen it was paid with, which then moves to the new
    # link: an unused link given back on expiry holds nothing to move.
    unused = live is not None and live.started_at is None and live.allowance_released_at is None
    technical, retired = await _technical_questions(
        scope, llm, application_id, live or await repository.latest_for(scope, application_id)
    )
    if not unused and not await hr_users.claim(
        db, scope.hr_user_id, Usage.AI_CALLS, 1, settings.free_interview_allowance
    ):
        raise ForbiddenError(
            _CALL_LIMIT.format(allowance=settings.free_interview_allowance),
            code="FREE_INTERVIEWS_USED",
        )
    if live is not None:
        live.status = InterviewStatus.CANCELLED
        if unused:
            # Its screen is the new link's now.
            live.allowance_released_at = _now()
        # Before the insert: one live link per candidate is a unique index.
        await db.flush()

    interview = await _create_and_send(db, scope, mailer, settings, subject, technical, retired)
    await audit_logs.record(
        db,
        action=RESENT,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=interview.id,
    )
    return interview


async def _give_back(db: AsyncSession, interview: Interview) -> None:
    """Give back the AI phone screen this link was paid with, if nobody ever
    started a call on it (2026-09-29): the HR paid for a screen, not for an
    email. **Once**: a link that has given it back, or moved it to the link
    that replaced it, gives nothing again. A started call spent it, whatever
    became of the call."""
    if interview.started_at is not None or interview.allowance_released_at is not None:
        return
    await hr_users.release(db, interview.hr_user_id, Usage.AI_CALLS, 1)
    interview.allowance_released_at = _now()
    logger.info(
        "an unused interview link gave its AI phone screen back",
        extra={
            "event": CALL_GIVEN_BACK,
            "hrUserId": str(interview.hr_user_id),
            "interviewId": str(interview.id),
        },
    )


# One sweep's worth: links expire one at a time, and the next run takes the rest.
GIVE_BACK_BATCH = 500


async def give_back_expired(db: AsyncSession) -> int:
    """Give back the screen of every link that ran out with no call started on
    it, and say how many. **Locked and skipped past**: a resend or a start
    racing the sweep holds its row, and is left for the next run."""
    expired = await repository.expired_holding_a_screen(db, _now(), GIVE_BACK_BATCH)
    for interview in expired:
        await _give_back(db, interview)
    await db.flush()
    return len(expired)


async def cancel_for_closed_job(
    db: AsyncSession, scope: Scope, settings: Settings, job_id: UUID
) -> int:
    """Stop every link still working for a closed opening's candidates, and
    say how many. **Nobody is emailed**: a candidate who opens theirs is told
    the role has been filled (`_public_state`). Pausing and archiving do not
    come here; their links keep their date and work again on a resume.

    **A call that may still be under way is left to finish** and send its
    recording; `start` refuses that link another attempt."""
    now = _now()
    in_call_since = now - (
        CALL_OPEN_WINDOW + timedelta(seconds=settings.interview_max_seconds) + UPLOAD_GRACE
    )
    live = [
        interview
        for interview in await repository.live_among(scope, applications.of_job(scope, job_id), now)
        if interview.started_at is None or interview.started_at <= in_call_since
    ]
    for interview in live:
        interview.status = InterviewStatus.CANCELLED
        await _give_back(db, interview)
    await db.flush()
    if live:
        logger.info(
            "a closed opening cancelled its interview links",
            extra={
                "event": CANCELLED_ON_CLOSE,
                "hrUserId": str(scope.hr_user_id),
                "jobId": str(job_id),
                "count": len(live),
            },
        )
    return len(live)


async def _create_and_send(
    db: AsyncSession,
    scope: Scope,
    mailer: Mailer,
    settings: Settings,
    subject: applications.InterviewSubject,
    technical: list[str],
    retired: list[str],
) -> Interview:
    """The row, then the email. **A send that fails keeps the row** with no
    `email_sent_at`, so the candidate page says the email did not go and offers
    a resend, rather than the move that led here failing with it."""
    token = secrets.token_urlsafe(32)
    questions = script.questions_for(
        job_title=subject.job_title, company=subject.company, technical=technical
    )
    interview = await repository.insert(
        scope,
        Interview(
            application_id=subject.application_id,
            token_hash=_hash(token),
            expires_at=_now() + timedelta(days=settings.interview_link_days),
            questions=questions,
            # Each question's points, saved with the link (2026-10-02), so a
            # later change to the weights never rescores this interview.
            question_weights=script.question_weights(questions),
            retired_questions=retired or None,
        ),
    )
    link = settings.public_base_url.rstrip("/") + LINK_PATH.format(token=token)
    try:
        await mailer.send_interview_invite(
            email=subject.candidate_email or "",
            candidate_name=_first_name(subject.candidate_name) or "there",
            job_title=subject.job_title,
            company=subject.company,
            link=link,
            expires_on=interview.expires_at.strftime("%-d %B %Y"),
            minutes=settings.interview_max_seconds // 60,
        )
    except MailerError:
        logger.warning(
            "an interview link could not be emailed",
            extra={"event": "interview.invite_failed", "interviewId": str(interview.id)},
        )
    else:
        interview.email_sent_at = _now()
    await db.flush()
    logger.info(
        "an interview link was made",
        extra={
            "event": INVITED,
            "hrUserId": str(scope.hr_user_id),
            "interviewId": str(interview.id),
            "emailed": interview.email_sent_at is not None,
        },
    )
    return interview


# --- The HR's side ------------------------------------------------------------


async def latest_for(scope: Scope, application_id: UUID) -> Interview | None:
    return await repository.latest_for(scope, application_id)


async def had_a_call(scope: Scope, application_id: UUID) -> bool:
    """Whether this candidate ever completed an AI interview."""
    interview = await repository.latest_for(scope, application_id)
    return interview is not None and interview.completed_at is not None


async def rejected_by_call(scope: Scope, application_id: UUID) -> bool:
    """Whether this candidate's latest AI interview failed them, which is the
    rejection the HR may overrule to shortlisted (2026-09-29)."""
    interview = await repository.latest_for(scope, application_id)
    return (
        interview is not None
        and interview.status == InterviewStatus.COMPLETED
        and interview.result == InterviewResult.FAIL
    )


_AWAITING_RESULT = (
    "The AI interview for this candidate has not finished yet. Decide once its result is in, "
    "or when the link has expired."
)


def awaiting_result(interview: Interview | None) -> bool:
    """Whether the candidate's AI interview is under way or to be scored: a
    live link a call was started on, or a call that is not scored yet. A link
    nobody has started, an expired or replaced one, or no interview at all, is
    not waiting (2026-09-29)."""
    if interview is None:
        return False
    if state_of(interview) == InterviewStatus.INVITED:
        return interview.started_at is not None
    return interview.status == InterviewStatus.COMPLETED and interview.result is None


async def clear_for_decision(db: AsyncSession, scope: Scope, application_id: UUID) -> None:
    """Make way for the HR's own step out of the telephonic round.

    A call started or being scored holds it (2026-09-26): 409
    `INTERVIEW_PENDING` until the result is in. **A link nobody has started a
    call on is cancelled instead** (2026-09-29), with no email: the HR has
    decided, and the candidate who opens it is told it is no longer needed.
    """
    interview = await repository.latest_for(scope, application_id)
    if awaiting_result(interview):
        raise ConflictError(_AWAITING_RESULT, code="INTERVIEW_PENDING")
    if interview is None or state_of(interview) != InterviewStatus.INVITED:
        return
    interview.status = InterviewStatus.CANCELLED
    await _give_back(db, interview)
    await db.flush()
    logger.info(
        "an HR decision cancelled an unused interview link",
        extra={
            "event": CANCELLED_BY_DECISION,
            "hrUserId": str(scope.hr_user_id),
            "interviewId": str(interview.id),
        },
    )


async def recording_of(
    db: AsyncSession, scope: Scope, store: ObjectStore, ip: str, application_id: UUID
) -> tuple[bytes, str]:
    """The call's recording, for the candidate page to play. **Every play is
    audit-logged**: it is somebody's voice, and listening to it is the access
    worth accounting for, as opening a CV is."""
    interview = await repository.latest_for(scope, application_id)
    if interview is None or interview.recording_uri is None:
        raise NotFoundError("There is no recording for this candidate.")
    audio = await store.get(name=interview.recording_uri)
    await audit_logs.record(
        db,
        action=RECORDING_PLAYED,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=interview.id,
    )
    return audio, interview.recording_content_type or "audio/webm"


async def photo_of(
    db: AsyncSession, scope: Scope, store: ObjectStore, ip: str, application_id: UUID, index: int
) -> bytes:
    """One camera photo from the candidate's calls, for the candidate page.
    **Every view is audit-logged**, as a play of the recording is: it is the
    candidate's face."""
    interview = await repository.latest_for(scope, application_id)
    photos = (interview.photos or []) if interview else []
    if interview is None or not 0 <= index < len(photos):
        raise NotFoundError("There is no such photo for this candidate.")
    image = await store.get(name=str(photos[index]["uri"]))
    await audit_logs.record(
        db,
        action=PHOTO_VIEWED,
        hr_user_id=scope.hr_user_id,
        ip_address=ip,
        entity_type=ENTITY,
        entity_id=interview.id,
    )
    return image


# --- The candidate's side -----------------------------------------------------


@dataclass(frozen=True, slots=True)
class PublicInterview:
    """What the link's page may show: who it is for and with, and nothing else
    of the candidate's or the HR's."""

    state: str
    first_name: str | None
    job_title: str
    company: str | None
    question_count: int
    max_seconds: int


@dataclass(frozen=True, slots=True)
class Started:
    """What the page needs for one attempt, and no more (2026-10-01): the
    interviewer gets each line from the server, so the questions, the hike
    cap and the rest never reach the candidate's browser ahead of time."""

    # Which attempt this is, so a page that starts again is a new call.
    attempt: int
    question_count: int
    max_seconds: int
    # She runs the call by herself (`INTERVIEW_STYLE=simple`): her replies
    # carry no server tags, and she hangs up with `end_call`.
    simple: bool = False


async def _limit(client: Redis, key: str, quota: int) -> None:
    await rate_limit.take(client, key, quota, PUBLIC_WINDOW, key.split(":")[0])


async def _usable(db: AsyncSession, token: str, *, for_update: bool = False) -> Interview:
    """The interview behind a link that still works, or the reason it does not.
    `for_update` holds the row to the end of the request, for a change that
    must happen once."""
    interview = await repository.by_token_hash(db, _hash(token), for_update=for_update)
    if interview is None:
        raise NotFoundError(_NO_LINK)
    if interview.status == InterviewStatus.COMPLETED:
        raise ConflictError(_USED, code="INTERVIEW_COMPLETED")
    if interview.status == InterviewStatus.CANCELLED:
        # Cancelled by a resend, or by closing the opening, which the
        # candidate is told as such rather than to look for a newer email.
        subject = await applications.interview_subject(
            db, Scope(db, interview.hr_user_id), interview.application_id
        )
        if subject is not None and subject.job_closed:
            raise ConflictError(_ROLE_FILLED, code="INTERVIEW_ROLE_FILLED")
        if subject is not None and not subject.in_telephonic_round:
            raise ConflictError(_NO_LONGER_NEEDED, code="INTERVIEW_NOT_NEEDED")
        raise ConflictError(_REPLACED, code="INTERVIEW_REPLACED")
    if _expired(interview):
        raise ConflictError(_EXPIRED, code="INTERVIEW_EXPIRED")
    return interview


async def id_for_link(db: AsyncSession, token: str) -> UUID | None:
    """The interview a link opens, in any state, or `None`. For a candidate's
    report from the link's page, which names the interview by its id rather
    than keeping the token, the candidate's only credential."""
    interview = await repository.by_token_hash(db, _hash(token))
    return None if interview is None else interview.id


async def public_view(
    db: AsyncSession, client: Redis, settings: Settings, ip: str, token: str
) -> PublicInterview:
    """What the page shows before anything starts, including for a link that
    no longer works, so it can say why rather than a bare error."""
    await _limit(client, f"interview-lookup:{ip}", LOOKUP_PER_IP)
    interview = await repository.by_token_hash(db, _hash(token))
    if interview is None:
        raise NotFoundError(_NO_LINK)
    subject = await applications.interview_subject(
        db, Scope(db, interview.hr_user_id), interview.application_id
    )
    if subject is None:
        raise NotFoundError(_NO_LINK)
    return PublicInterview(
        state=_public_state(interview, subject),
        first_name=_first_name(subject.candidate_name),
        job_title=subject.job_title,
        company=subject.company,
        question_count=len(interview.questions),
        max_seconds=settings.interview_max_seconds,
    )


async def start(
    db: AsyncSession,
    client: Redis,
    llm: LlmClient,
    settings: Settings,
    ip: str,
    token: str,
) -> Started:
    """Consent given, an attempt begins, and the page gets its script. Every
    attempt starts from the first question. **No session yet**: the page
    connects through `open_call`, once, for this attempt.

    **A restart after a call asks new technical questions** (2026-10-01), so
    the candidate cannot hear them once, hang up and come back rehearsed. The
    other questions stay: their answers are facts, not something to prepare."""
    await _limit(client, f"interview-start:{ip}", START_PER_IP)
    # Locked: the attempt count is read, checked and raised, and two starts at
    # once would both see room under the cap, each minting a paid session.
    interview = await _usable(db, token, for_update=True)
    if interview.attempts >= MAX_ATTEMPTS:
        raise ConflictError(_TOO_MANY, code="TOO_MANY_ATTEMPTS")
    # Every start is a paid session on the HR's behalf, so a day's starts are
    # bounded per HR too, whatever links and addresses they come through.
    await rate_limit.guard(client, INTERVIEW_START, hr_user_id=interview.hr_user_id, ip=ip)

    scope = Scope(db, interview.hr_user_id)
    subject = await applications.interview_subject(db, scope, interview.application_id)
    if subject is None:
        raise NotFoundError(_NO_LINK)
    # Only a start: a call already under way when the HR pauses or closes is
    # allowed to finish and be sent.
    if subject.job_closed:
        raise ConflictError(_ROLE_FILLED, code="INTERVIEW_ROLE_FILLED")
    if not subject.job_recruiting:
        raise ConflictError(_PAUSED, code="INTERVIEW_PAUSED")

    if interview.call_id is not None:
        # The row stays locked over the model call, a few seconds: a second
        # start of the same link waits for this one rather than paying for
        # its own questions.
        await _retire_technical(scope, llm, interview)

    now = _now()
    interview.consented_at = interview.consented_at or now
    interview.started_at = now
    interview.attempts += 1
    # A new attempt is a new call, heard afresh.
    interview.call_id = None
    interview.heard = None
    interview.heard_state = None
    interview.heard_until = None
    await audit_logs.record(
        db,
        action=STARTED,
        hr_user_id=interview.hr_user_id,
        # Not the candidate's address: the trail is the HR's to read, and
        # where a candidate was is not theirs to know.
        ip_address=None,
        entity_type=ENTITY,
        entity_id=interview.id,
    )
    await db.flush()
    return Started(
        attempt=interview.attempts,
        question_count=len(interview.questions),
        max_seconds=settings.interview_max_seconds,
        simple=settings.interview_style == "simple",
    )


async def _retire_technical(scope: Scope, llm: LlmClient, interview: Interview) -> None:
    """Swap the link's technical questions for ones no attempt has asked. The
    old ones go to `retired_questions`, which the new ones are written to
    avoid. **Never refuses a start**: with nothing new to ask (no model
    answer and no unused fallback), the questions stay as they were."""
    retired = [*(interview.retired_questions or []), *script.technical_of(interview.questions)]
    fresh = await applications.interview_questions(
        scope, llm, interview.application_id, script.TECHNICAL_QUESTIONS, asked=retired
    )
    if not fresh:
        return
    interview.questions = script.with_technical(interview.questions, fresh)
    interview.retired_questions = retired
    logger.info(
        "a restarted interview got new technical questions",
        extra={
            "event": QUESTIONS_RETIRED,
            "hrUserId": str(interview.hr_user_id),
            "interviewId": str(interview.id),
            "retired": len(retired),
        },
    )


@dataclass(frozen=True, slots=True)
class OpenedInterviewCall:
    """A call the server opened for an attempt: the answer the page connects
    with, and what the listener needs to hear it."""

    answer_sdp: str
    call_id: str
    interview_id: UUID
    hr_user_id: UUID
    max_seconds: int
    # Her first line, word for word, so the conductor can check it was said.
    greeting: str
    # The agenda the server holds for the call (`agenda.py`): the lines the
    # interviewer gets from `next_question`, in order.
    opening: str
    questions: list[str]
    closing: str
    technical: list[int]
    notes: dict[int, str]
    # Whether she runs this call by herself (`simple_call.py`) or the server
    # decides every turn (`conductor.py`), by `INTERVIEW_STYLE`.
    simple: bool = False


async def open_call(
    db: AsyncSession,
    client: Redis,
    voice: VoiceClient,
    settings: Settings,
    ip: str,
    token: str,
    offer_sdp: str,
) -> OpenedInterviewCall:
    """Open the paid call for the attempt `start` began, **once**, from the
    page's WebRTC offer, with our key and our instructions. The caller then
    listens to it (`listener.py`).

    Locked, and refused once this attempt has a call: a page that could open
    calls at will would be a way to run sessions on our account. And refused
    for an attempt started long ago, since a start is where the limits are.
    """
    await _limit(client, f"interview-call:{ip}", START_PER_IP)
    interview = await _usable(db, token, for_update=True)
    started_at = interview.started_at
    if started_at is None or _now() - started_at > CALL_OPEN_WINDOW:
        raise ConflictError(_START_FIRST, code="INTERVIEW_NOT_STARTED")
    if interview.call_id is not None:
        raise ConflictError(_ALREADY_CONNECTED, code="CALL_ALREADY_OPEN")
    # **No camera, no interview** (2026-09-29): this attempt's first photo is
    # in before a paid session is opened, so somebody else answering for the
    # candidate is on camera, or there is no call.
    if not any(item.get("attempt") == interview.attempts for item in interview.photos or []):
        raise ConflictError(_CAMERA_REQUIRED, code="CAMERA_REQUIRED")

    scope = Scope(db, interview.hr_user_id)
    subject = await applications.interview_subject(db, scope, interview.application_id)
    if subject is None:
        raise NotFoundError(_NO_LINK)
    first_name = _first_name(subject.candidate_name)
    max_minutes = max(1, settings.interview_max_seconds // 60)
    greeting = script.greeting(first_name=first_name, company=subject.company)
    questions = list(interview.questions)
    simple = settings.interview_style == "simple"
    if simple:
        opened = await voice.open_call(
            offer_sdp=offer_sdp,
            instructions=script.simple_instructions(
                first_name=first_name,
                job_title=subject.job_title,
                company=subject.company,
                max_minutes=max_minutes,
                questions=questions,
                facts=script.simple_facts(
                    job_title=subject.job_title,
                    work_mode=subject.job_work_mode,
                    job_location=subject.job_location,
                    experience=subject.job_experience,
                    notice_period=subject.job_notice_period,
                ),
                description=script.without_pay(subject.job_description),
            ),
            tools=script.simple_tools(),
            replies_by_itself=True,
        )
    else:
        opened = await voice.open_call(
            offer_sdp=offer_sdp,
            instructions=script.instructions(
                first_name=first_name,
                job_title=subject.job_title,
                company=subject.company,
                max_minutes=max_minutes,
                greeting=greeting,
                role_facts=script.role_facts(
                    job_title=subject.job_title,
                    work_mode=subject.job_work_mode,
                    job_location=subject.job_location,
                ),
            ),
            tools=script.tools(),
        )
    interview.call_id = opened.call_id
    interview.heard_state = HeardState.LISTENING
    await db.flush()
    return OpenedInterviewCall(
        answer_sdp=opened.answer_sdp,
        call_id=opened.call_id,
        interview_id=interview.id,
        hr_user_id=interview.hr_user_id,
        max_seconds=settings.interview_max_seconds,
        greeting=greeting,
        opening=script.opening(job_title=subject.job_title, max_minutes=max_minutes),
        questions=questions,
        closing=script.CLOSING,
        technical=script.technical_positions(questions),
        notes=_answer_notes(questions),
        simple=simple,
    )


def _answer_notes(questions: list[str]) -> dict[int, str]:
    """What to do with an answer, by question: the salary one is asked and
    noted, never negotiated (`script.SALARY_NOTE`)."""
    return {
        index: script.SALARY_NOTE
        for index, question in enumerate(questions)
        if question == script.SALARY_QUESTION
    }


async def store_hearing(
    db: AsyncSession,
    scope: Scope,
    interview_id: UUID,
    call_id: str,
    *,
    heard: list[dict[str, Any]],
    state: HeardState,
) -> None:
    """Keep what the line into `call_id` heard. **Only for that call**: the
    candidate may have started again since, and a newer attempt's call is not
    this one's to overwrite."""
    interview = await repository.get(scope, interview_id)
    if interview is None or interview.call_id != call_id:
        return
    interview.heard = heard
    interview.heard_state = state
    interview.heard_until = _now()
    await db.flush()
    logger.info(
        "an interview call was heard",
        extra={
            "event": HEARD,
            "hrUserId": str(scope.hr_user_id),
            "interviewId": str(interview_id),
            "state": state,
            "stretches": len(heard),
        },
    )


@dataclass(frozen=True, slots=True)
class Upload:
    """One file from the page, as it arrived."""

    data: bytes
    content_type: str


def _checked(upload: Upload) -> str:
    """The recording's type, or a refusal. The type is what the browser said;
    it decides only the file's name and how it is played back."""
    kind = upload.content_type.split(";")[0].strip().lower()
    if kind not in RECORDING_TYPES:
        raise UnprocessableError("The recording must be WebM, Ogg or MP4 audio.")
    if not upload.data or len(upload.data) > MAX_RECORDING_BYTES:
        raise UnprocessableError("The recording is empty or too large.")
    return kind


async def admit_recording(db: AsyncSession, client: Redis, ip: str, token: str) -> None:
    """Whether a recording may be sent for this link at all, asked **before the
    body is parsed**. The body is up to two recordings, so a caller with a
    made-up token or no quota left is refused before it is received.

    `finish` checks the link again, since it is the one that writes.
    """
    await _limit(client, f"interview-recording:{ip}", RECORDING_PER_IP)
    await _usable(db, token)


async def admit_photo(db: AsyncSession, client: Redis, ip: str, token: str) -> None:
    """Whether a photo may be sent for this link at all, asked before the body
    is parsed, as `admit_recording` is."""
    await _limit(client, f"interview-photo:{ip}", PHOTO_PER_IP)
    await _usable(db, token)


async def add_photo(
    db: AsyncSession, store: ObjectStore, settings: Settings, token: str, photo: Upload
) -> None:
    """Keep one camera photo from the attempt under way (2026-09-29). From its
    start, since the first photo is what opens the call, to its length and a
    little after (the last photo is taken as the call closes), and a few per
    attempt: a page that could send photos at will would be a way to fill the
    bucket.

    **Checked to be a JPEG by its bytes**, not by what the browser says it is:
    it is shown to the HR as an image, and nothing else should be."""
    interview = await _usable(db, token, for_update=True)
    started_at = interview.started_at
    if (
        started_at is None
        or _now() - started_at > timedelta(seconds=settings.interview_max_seconds) + PHOTO_GRACE
    ):
        raise ConflictError(_NO_CALL, code="INTERVIEW_NOT_CONNECTED")
    photos = list(interview.photos or [])
    if sum(1 for item in photos if item.get("attempt") == interview.attempts) >= (
        PHOTOS_PER_ATTEMPT
    ):
        raise ConflictError(_PHOTOS_TAKEN, code="INTERVIEW_PHOTOS_TAKEN")
    if not photo.data.startswith(b"\xff\xd8\xff") or len(photo.data) > MAX_PHOTO_BYTES:
        raise UnprocessableError("The photo must be a JPEG of at most 100 KB.")

    uri = await store.put(folder=PHOTO_FOLDER, data=photo.data, content_type=PHOTO_TYPE)
    photos.append({"uri": uri, "attempt": interview.attempts, "takenAt": _now().isoformat()})
    interview.photos = photos
    await audit_logs.record(
        db,
        action=PHOTO_TAKEN,
        hr_user_id=interview.hr_user_id,
        # Not the candidate's address, as for the start.
        ip_address=None,
        entity_type=ENTITY,
        entity_id=interview.id,
    )
    await db.flush()
    logger.info(
        "an interview photo was kept",
        extra={
            "event": PHOTO_TAKEN,
            "hrUserId": str(interview.hr_user_id),
            "interviewId": str(interview.id),
            "attempt": interview.attempts,
        },
    )


async def finish(
    db: AsyncSession,
    store: ObjectStore,
    token: str,
    *,
    call: Upload,
    microphone: Upload,
    question_marks: list[int],
) -> Interview:
    """The call is over and complete: keep the recording, mark the interview
    done, which uses the link up, and leave the scoring to the worker.

    `question_marks` is when each question was put to the candidate, in
    milliseconds from the start of the recording. It only places answers under
    questions; **nothing the browser says about what was said is kept**.
    """
    # Locked, so two uploads at once cannot both complete it: the second waits,
    # then finds it COMPLETED.
    interview = await _usable(db, token, for_update=True)
    if interview.started_at is None:
        raise ConflictError(_NOT_STARTED, code="INTERVIEW_NOT_STARTED")
    marks = question_marks[: len(interview.questions)]
    if any(mark < 0 for mark in marks) or marks != sorted(marks):
        raise UnprocessableError("The question timings are not in order.")

    call_type = _checked(call)
    microphone_type = _checked(microphone)
    interview.recording_uri = await store.put(
        folder="interviews", data=call.data, content_type=call_type
    )
    interview.recording_content_type = call_type
    interview.microphone_uri = await store.put(
        folder="interviews", data=microphone.data, content_type=microphone_type
    )
    interview.question_marks = marks
    interview.status = InterviewStatus.COMPLETED
    interview.completed_at = _now()
    await audit_logs.record(
        db,
        action=COMPLETED,
        hr_user_id=interview.hr_user_id,
        ip_address=None,
        entity_type=ENTITY,
        entity_id=interview.id,
    )
    await db.flush()
    logger.info(
        "an interview was completed",
        extra={
            "event": COMPLETED,
            "hrUserId": str(interview.hr_user_id),
            "interviewId": str(interview.id),
            "questionsAsked": len(marks),
        },
    )
    return interview


# --- A whole call whose recording never came ----------------------------------

# How long after the server's line closed on a call the page's upload may still
# arrive: its own retries, and a slow connection sending two files.
UPLOAD_WAITED = timedelta(minutes=5)
# Past this a call is no longer looked at. Most calls the sweep reads are ones
# the candidate left before the end, which stay theirs to start again.
UPLOAD_GIVEN_UP = timedelta(minutes=30)
UNSENT_BATCH = 100


async def heard_not_sent(db: AsyncSession) -> list[tuple[UUID, UUID]]:
    """The calls `complete_unsent` may complete, as `(id, owner)`."""
    return await repository.heard_not_sent(db, UPLOAD_WAITED, UPLOAD_GIVEN_UP, UNSENT_BATCH)


def _heard_to_the_end(interview: Interview, max_seconds: int) -> bool:
    """Whether the call the server heard was a whole interview: the candidate
    answered the last question, or the time ran out. A call they left before
    either is not one, and the link stays theirs to start again."""
    last = len(interview.questions) - 1
    if any(item.get("question") == last for item in candidate_lines(interview.heard)):
        return True
    # Ended for going off topic: as far as the call was ever going to get.
    if ended_because(interview.heard) == script.ENDED_OFF_TOPIC:
        return True
    started, ended = interview.started_at, interview.heard_until
    return (
        started is not None
        and ended is not None
        and ended - started >= timedelta(seconds=max_seconds)
    )


async def complete_unsent(
    db: AsyncSession, scope: Scope, settings: Settings, interview_id: UUID
) -> bool:
    """Complete a call the server heard to its end whose recording never
    arrived (2026-09-29). **Our failure, not the candidate's**: an upload that
    failed, or a tab closed on it, used to leave the link unused, and the
    candidate had to sit the whole interview again. The score is made from
    the server's hearing either way, so it needs nothing from the page; the HR
    only has no recording to play, and is told so (`score`).

    Locked, as `finish` is, so an upload that lands at the same moment
    completes it once. Returns whether it completed it, for the caller to
    queue the score."""
    interview = await repository.get(scope, interview_id, for_update=True)
    if (
        interview is None
        or interview.status != InterviewStatus.INVITED
        or interview.heard_state != HeardState.HEARD
        or not _heard_to_the_end(interview, settings.interview_max_seconds)
    ):
        return False
    interview.status = InterviewStatus.COMPLETED
    # When the call ended, as the server heard it, so the hearing is whole.
    interview.completed_at = interview.heard_until
    await audit_logs.record(
        db,
        action=COMPLETED,
        hr_user_id=interview.hr_user_id,
        ip_address=None,
        entity_type=ENTITY,
        entity_id=interview.id,
    )
    await db.flush()
    logger.warning(
        "an interview was completed without its recording",
        extra={
            "event": COMPLETED_UNSENT,
            "hrUserId": str(interview.hr_user_id),
            "interviewId": str(interview.id),
        },
    )
    return True


# --- The score, on the worker -------------------------------------------------


# What the HR reads when the call could not be scored, on the page and in the
# email.
UNSCORED_SUMMARY = "The call could not be scored automatically. Listen to the recording and decide."
# Before the summary of a call completed without its recording.
NO_RECORDING_NOTE = (
    "The call's recording did not reach us, so there is none to play. "
    "This is marked from what our server heard on the call."
)

# The results the HR is emailed about, by name (2026-10-03): the ones that
# ask something of them. A rejection is on the candidate page and needs
# nothing, and a result added later sends nothing until it is listed here.
_RESULT_WORDS = {
    InterviewResult.PASS: "Passed, shortlisted",
    InterviewResult.UNSURE: "Needs your decision",
}


async def score(
    db: AsyncSession,
    scope: Scope,
    store: ObjectStore,
    voice: VoiceClient,
    llm: LlmClient,
    mailer: Mailer,
    settings: Settings,
    interview_id: UUID,
) -> str | None:
    """Mark, decide, move, tell the HR. **Once**: a redelivered task finds the
    result already written and stops. A failure part-way raises, so the queue
    retries it, nothing is moved until the marks are in.

    **Marked from what the server heard on the call** (`heard`, from the
    listener), never from the browser's upload, which a page can be made to
    forge. A call the server did not hear whole (its line was lost, closed
    early, or it hung up on a page that rewrote the session) is still marked,
    from the uploaded recording, **for the HR to read, and always goes to the
    HR**: an upload never moves anybody. Raises `StillListening` while the
    line is open, so the queue tries again once it has closed.

    Returns the candidate-only recording, which the score no longer needs, for
    the caller to delete **once this has committed**. Deleted here, a failure
    after it left the row naming a file that was gone, and every retry then
    failed on reading it.
    """
    interview = await repository.get(scope, interview_id)
    if interview is None or interview.result is not None:
        return None
    if interview.heard_state == HeardState.LISTENING and not _line_overdue(interview):
        raise StillListening(str(interview.id))

    doubt = _doubt_about_the_hearing(interview)
    try:
        if doubt is None:
            heard = assessment.from_the_call(interview.heard or [], list(interview.questions))
        elif interview.microphone_uri is None:
            raise ObjectNotFound(interview.id.hex)
        else:
            extension = RECORDING_TYPES.get(interview.recording_content_type or "", "webm")
            heard = assessment.split_by_question(
                await _transcribed(
                    store, voice, interview.microphone_uri, f"microphone.{extension}"
                ),
                interview.question_marks or [],
                list(interview.questions),
            )
    except ObjectNotFound:
        # No retry brings a file back, so the HR decides now rather than after
        # every attempt has failed on it.
        logger.error(
            "an interview's recording is not in the bucket",
            extra={
                "event": UNSCORED,
                "hrUserId": str(scope.hr_user_id),
                "interviewId": str(interview.id),
                "cause": "object_missing",
            },
        )
        await _leave_to_the_hr(db, scope, mailer, settings, interview)
        return None

    subject = await applications.interview_subject(db, scope, interview.application_id)
    job_title = subject.job_title if subject else "the role"
    prompt = load_prompt(assessment.PROMPT_NAME, assessment.PROMPT_VERSION)
    completion = await llm.complete(
        prompt=assessment.render(
            prompt.text, job_title=job_title, salary_range=_range_words(subject)
        ),
        # What the candidate said, as its own message (T16.2): never read as
        # part of the rules, whatever it says.
        data=assessment.transcript(heard),
        prompt_version=prompt.version,
        expecting=assessment.Assessment,
        reasoning_effort="low",
    )
    marked = completion.content
    reached = assessment.questions_reached(interview.heard, interview.question_marks)
    # The opening's bar as it is now (2026-10-01): a bar changed later
    # re-marks no call, as it re-screens no CV.
    bar = assessment.cutoffs(subject.min_match_percent) if subject else assessment.DEFAULT_CUTOFFS
    # Out of 100 by the weights saved with the link (2026-10-02); a link made
    # before them is scored on the average, as it always was.
    weights = interview.question_weights
    result = assessment.result_of(marked, heard, reached, bar, weights)
    if doubt is not None:
        # Not a failure, nobody is rejected on a suspicion; the HR decides,
        # and is told why first.
        result = InterviewResult.UNSURE
        logger.warning(
            "an interview was marked from its upload, so the HR decides",
            extra={
                "event": "interview.not_heard",
                "hrUserId": str(scope.hr_user_id),
                "interviewId": str(interview.id),
                "heardState": interview.heard_state,
            },
        )

    # What the interviewer said is checked too (2026-10-01): she replies by
    # herself, and a slip is the HR's to weigh, never a pass.
    slips = assessment.interviewer_slips(interview.heard)
    if slips:
        result = InterviewResult.UNSURE

    interview.answers = assessment.stored(marked, heard, weights)
    score = (
        assessment.weighted_total(marked, heard, reached, weights) if weights is not None else None
    )
    interview.score = score
    # What the HR should check before the next round, and the plain facts:
    # apart because the email puts the first in its "Check" box (2026-10-03).
    flags = [
        doubt or (None if interview.recording_uri else NO_RECORDING_NOTE),
        *slips,
        _off_topic_note(interview.heard),
        _notice_flag(marked, subject),
    ]
    facts = [
        assessment.salary_line(marked, subject.max_hike_percent if subject else None),
        (
            _score_against_the_bar(score, bar, subject)
            if score is not None
            else _against_the_bar(assessment.average_of(marked, heard, reached), bar, subject)
        ),
    ]
    said = [note for note in [*flags, *facts] if note]
    interview.notes = said
    interview.summary = " ".join([*said, marked.summary.strip()])
    interview.highlights = _phrases(marked.highlights)
    interview.follow_ups = _phrases(marked.follow_ups)
    interview.result = result
    interview.scored_at = _now()
    # The candidate-only track has done its job; the call's recording stays.
    finished_with = interview.microphone_uri
    interview.microphone_uri = None
    await db.flush()

    if result != InterviewResult.UNSURE:
        await applications.move_after_interview(
            db, scope, interview.application_id, passed=result == InterviewResult.PASS
        )

    logger.info(
        "an interview was scored",
        extra={
            "event": SCORED,
            "hrUserId": str(scope.hr_user_id),
            "interviewId": str(interview.id),
            "result": result,
            "model": completion.model_name,
        },
    )
    await _tell_the_hr(
        db,
        scope,
        mailer,
        settings,
        interview,
        subject,
        result,
        summary=marked.summary.strip(),
        facts=[note for note in facts if note],
        to_check=[note for note in flags if note] + interview.follow_ups,
    )
    return finished_with


async def give_up_scoring(
    db: AsyncSession, scope: Scope, mailer: Mailer, settings: Settings, interview_id: UUID
) -> None:
    """The score task has run out of retries: hand this interview to the HR.

    Without it the call stayed COMPLETED with no result for good, and
    `awaiting_result` held the HR's own decision behind it (409
    `INTERVIEW_PENDING`) with nothing left that would ever lift it. Nobody is
    moved: the HR has the recording and decides. A result already written, by
    an attempt that got further than this one knew, is left alone."""
    interview = await repository.get(scope, interview_id)
    if interview is None or interview.result is not None:
        return
    logger.warning(
        "an interview could not be scored",
        extra={
            "event": UNSCORED,
            "hrUserId": str(scope.hr_user_id),
            "interviewId": str(interview.id),
            "cause": "retries_exhausted",
        },
    )
    await _leave_to_the_hr(db, scope, mailer, settings, interview)


async def _leave_to_the_hr(
    db: AsyncSession, scope: Scope, mailer: Mailer, settings: Settings, interview: Interview
) -> None:
    """Needs your decision, with no marks, and the HR told so as usual."""
    interview.result = InterviewResult.UNSURE
    interview.score = None
    interview.summary = UNSCORED_SUMMARY
    interview.notes = None
    interview.highlights = None
    interview.follow_ups = None
    await db.flush()
    subject = await applications.interview_subject(db, scope, interview.application_id)
    await _tell_the_hr(
        db,
        scope,
        mailer,
        settings,
        interview,
        subject,
        InterviewResult.UNSURE,
        summary=UNSCORED_SUMMARY,
        facts=[],
        to_check=[],
    )


async def _transcribed(
    store: ObjectStore, voice: VoiceClient, name: str, file_name: str
) -> list[tuple[float, float, str]]:
    segments = await voice.transcribe(audio=await store.get(name=name), file_name=file_name)
    return [(item.start, item.end, item.text) for item in segments]


class StillListening(TryLater):
    """The server's line into the call has not closed yet: score it later."""


# How long before the call ended (the upload) the line may have closed and
# still count as having heard it: the upload's own delay, and a slow close.
HEARD_TO_THE_END = timedelta(seconds=30)

# How long after the call ended (the upload) its line may still be LISTENING
# before it is taken to have died without saying so. A line closes within
# seconds of the call; this is the listener's own store, and room. Measured
# from the end of the call rather than its start, so it does not depend on the
# worker and the API agreeing on how long an interview may be.
LINE_GIVEN_UP_AFTER = timedelta(minutes=2)


def _line_overdue(interview: Interview) -> bool:
    ended_at = interview.completed_at
    return ended_at is None or _now() - ended_at > LINE_GIVEN_UP_AFTER


def _doubt_about_the_hearing(interview: Interview) -> str | None:
    """Why the server's hearing of the call cannot be marked from, or None
    when it can: the line heard the call, and stayed open to its end."""
    if interview.heard_state == HeardState.TAMPERED:
        return (
            "The interview page tried to change the interviewer's instructions, so the call "
            "was ended. This is marked from the candidate's upload, for you to decide."
        )
    heard_whole = (
        interview.heard_state == HeardState.HEARD
        and interview.heard_until is not None
        and interview.completed_at is not None
        and interview.heard_until >= interview.completed_at - HEARD_TO_THE_END
    )
    if heard_whole:
        return None
    return (
        "Our server could not hear the whole call, so this is marked from the candidate's "
        "upload, for you to decide."
    )


def _off_topic_note(heard: list[dict[str, Any]] | None) -> str | None:
    """How often the candidate went off topic, for the HR (2026-10-01)."""
    count = off_topic_count(heard)
    if count == 0:
        return None
    times = "once" if count == 1 else f"{count} times"
    ended = ", so the call was ended" if ended_because(heard) == script.ENDED_OFF_TOPIC else ""
    return f"The candidate went off topic {times}{ended}."


def _notice_flag(
    marked: assessment.Assessment, subject: applications.InterviewSubject | None
) -> str | None:
    """A notice period past the longest the role accepts, or none given
    (2026-10-03), for the HR: a flag, never a mark (2026-10-02)."""
    days, limit = marked.notice_period_days, subject.max_notice_days if subject else None
    if days is None:
        return "Notice period was not given."
    if limit is None or days <= limit:
        return None
    return f"Notice: {days} days, and this opening accepts up to {limit}."


def _score_against_the_bar(
    total: int, bar: assessment.Cutoffs, subject: applications.InterviewSubject | None
) -> str:
    """The score out of 100 and what this opening's bar asks of it."""
    whose = f"this opening's {subject.min_match_percent}% bar" if subject else "the default bar"
    return (
        f"Score {total}/100; {whose} passes at {bar.pass_average * 10:g} "
        f"and rejects under {bar.fail_average * 10:g}."
    )


def _against_the_bar(
    average: float, bar: assessment.Cutoffs, subject: applications.InterviewSubject | None
) -> str:
    """The average and what this opening's bar asks of it, so the HR can see
    why a call passed, failed or was left to them."""
    whose = f"this opening's {subject.min_match_percent}% bar" if subject else "the default bar"
    return (
        f"Average mark {average:.1f} of 10; {whose} passes at {bar.pass_average:g} "
        f"and rejects under {bar.fail_average:g}."
    )


def _phrases(items: list[str]) -> list[str]:
    """The model's short list, blanks dropped, three at most as it was asked."""
    return [item.strip() for item in items if item.strip()][:3]


def _range_words(subject: applications.InterviewSubject | None) -> str:
    """The opening's salary range as the marking prompt reads it."""
    if subject is None or subject.salary_max_lpa is None:
        return "not stated"
    low = f"{subject.salary_min_lpa:g} to " if subject.salary_min_lpa is not None else "up to "
    return f"{low}{subject.salary_max_lpa:g} LPA"


async def _tell_the_hr(
    db: AsyncSession,
    scope: Scope,
    mailer: Mailer,
    settings: Settings,
    interview: Interview,
    subject: applications.InterviewSubject | None,
    result: InterviewResult,
    *,
    summary: str,
    facts: list[str],
    to_check: list[str],
) -> None:
    """The result, emailed: the model's account, the plain facts,
    and two boxes, its good signs and what to check before the next round
    (the app's own flags first). A send that fails is logged and left: the
    result is on the candidate page either way. Only for the results in
    `_RESULT_WORDS`: a pass or one that needs their decision."""
    words = _RESULT_WORDS.get(result)
    if words is None:
        return
    addresses = await hr_users.emails_of(db, [scope.hr_user_id])
    email = addresses.get(scope.hr_user_id)
    if email is None:
        return
    try:
        await mailer.send_interview_result(
            email=email,
            candidate_name=(subject.candidate_name if subject else None) or "A candidate",
            job_title=subject.job_title if subject else "your opening",
            result=words,
            summary=summary,
            facts=facts,
            good_signs=interview.highlights or [],
            to_check=to_check,
            link=settings.public_base_url.rstrip("/")
            + CANDIDATE_PAGE_PATH.format(application_id=interview.application_id),
        )
    except MailerError:
        logger.warning(
            "an interview result could not be emailed",
            extra={"event": "interview.result_email_failed", "interviewId": str(interview.id)},
        )


# --- Forgetting (T30) ---------------------------------------------------------


async def forget_for(db: AsyncSession, store: ObjectStore, application_ids: Sequence[UUID]) -> int:
    """Delete these candidates' recordings and photos, and blank what was said, for
    erasure and the retention purge. Files first, as everywhere: a crash leaves
    a row naming a deleted file, which the next run finishes. Returns how many
    files went."""
    removed = 0
    for interview in await repository.of_applications(db, application_ids):
        photos = [str(item["uri"]) for item in interview.photos or []]
        for name in (interview.recording_uri, interview.microphone_uri, *photos):
            if name is not None:
                await store.delete(name=name)
                removed += 1
        interview.recording_uri = None
        interview.microphone_uri = None
        # Their face, as much as the recording is their voice.
        interview.photos = None
        interview.answers = None
        interview.summary = None
        interview.notes = None
        interview.highlights = None
        interview.follow_ups = None
        # What the server heard on the call is their words too.
        interview.heard = None
    await db.flush()
    return removed
