"""Reports, ratings and contact messages: kept in `feedback`, and emailed to
the owner's inbox when this environment names one (`FEEDBACK_INBOX`).

**Kept first, emailed after the commit.** The row is the record; the email is
how somebody finds out today. A send that fails is logged and the row stays,
so a provider outage loses nobody's complaint.
"""

import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from uuid import UUID

from fastapi import BackgroundTasks
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import Settings
from app.core.errors import UnprocessableError
from app.core.mailer import Mailer, MailerError
from app.core.ownership import Scope
from app.features.applications import service as applications
from app.features.feedback import repository
from app.features.feedback.model import Feedback, FeedbackKind, FeedbackTopic
from app.features.hr_users import service as hr_users
from app.features.interviews import service as interviews
from app.features.jobs import service as jobs

logger = logging.getLogger(__name__)

# How many CVs an HR has sent when they are asked for a rating, once each.
# The first is when they have seen the product work at all; the later ones are
# when they have lived with it.
RATING_MILESTONES = (1, 25, 100)

# What an HR may report on, and what each is about. A report on a job's
# requirements names the opening; the rest name one application.
_ABOUT_A_JOB = {FeedbackTopic.JOB_EXTRACTION}
_ABOUT_AN_APPLICATION = {
    FeedbackTopic.CV_EXTRACTION,
    FeedbackTopic.CV_SCREENING,
    FeedbackTopic.PRESCREEN_QUESTIONS,
    FeedbackTopic.INTERVIEW,
}
REPORT_TOPICS = frozenset(_ABOUT_A_JOB | _ABOUT_AN_APPLICATION | {FeedbackTopic.GENERAL})

# What the contact page offers, and the candidate's report from a call.
CONTACT_TOPICS = frozenset(
    {
        FeedbackTopic.GENERAL,
        FeedbackTopic.COMPLAINT,
        FeedbackTopic.PRIVACY,
        FeedbackTopic.BILLING,
        FeedbackTopic.INTERVIEW_CALL,
    }
)

# Generous for a person, tight for a script: nobody reports thirty things in an
# hour, and the contact form is open to the internet.
REPORT_LIMIT = rate_limit.Limit("feedback", per_account=30, per_ip=60, window=timedelta(hours=1))
CONTACT_PER_IP = 5
CONTACT_WINDOW = timedelta(hours=1)

_FACES = {1: "Very unhappy", 2: "Unhappy", 3: "Okay", 4: "Happy", 5: "Very happy"}

_TOPIC_WORDS = {
    FeedbackTopic.JOB_EXTRACTION: "Job requirements extraction",
    FeedbackTopic.CV_EXTRACTION: "CV details extraction",
    FeedbackTopic.CV_SCREENING: "CV screening",
    FeedbackTopic.PRESCREEN_QUESTIONS: "Pre-screen questions",
    FeedbackTopic.INTERVIEW: "Voice interview result",
    FeedbackTopic.INTERVIEW_CALL: "Voice interview call (candidate)",
    FeedbackTopic.GENERAL: "General",
    FeedbackTopic.COMPLAINT: "Complaint",
    FeedbackTopic.PRIVACY: "Privacy",
    FeedbackTopic.BILLING: "Billing",
    FeedbackTopic.EXPERIENCE: "Experience",
}

_NOTHING_SAID = "Pick a reason or write a few words, so we know what went wrong."


async def report(
    db: AsyncSession,
    scope: Scope,
    client: Redis,
    mailer: Mailer,
    later: BackgroundTasks,
    settings: Settings,
    ip: str,
    *,
    topic: FeedbackTopic,
    subject_id: UUID | None,
    reason: str | None,
    message: str | None,
    page: str | None,
) -> None:
    """An HR saying something the product did is wrong.

    `NotFoundError` when `subject_id` is not the caller's opening or
    application, the same answer as for one that never existed.
    """
    if topic not in REPORT_TOPICS:
        raise UnprocessableError("That is not something a report can be about.")
    if not reason and not message:
        raise UnprocessableError(_NOTHING_SAID)
    await _check_subject(scope, topic, subject_id)

    await rate_limit.guard(client, REPORT_LIMIT, hr_user_id=scope.hr_user_id, ip=ip)
    await rate_limit.record(client, REPORT_LIMIT, hr_user_id=scope.hr_user_id, ip=ip)

    feedback = await repository.insert(
        db,
        Feedback(
            hr_user_id=scope.hr_user_id,
            kind=FeedbackKind.REPORT,
            topic=topic,
            subject_id=subject_id,
            reason=reason,
            message=message,
            page=page,
        ),
    )
    await _email_as_hr(db, scope.hr_user_id, mailer, later, settings, feedback)


async def _check_subject(scope: Scope, topic: FeedbackTopic, subject_id: UUID | None) -> None:
    if topic in _ABOUT_A_JOB or topic in _ABOUT_AN_APPLICATION:
        if subject_id is None:
            raise UnprocessableError("Say which one this report is about.")
        if topic in _ABOUT_A_JOB:
            await jobs.get(scope, subject_id)
        else:
            await applications.require(scope, subject_id)
    elif subject_id is not None:
        raise UnprocessableError("A general report is not about one thing.")


async def rating_due(db: AsyncSession, scope: Scope) -> int | None:
    """The milestone to ask this HR to rate now, or `None`.

    The highest one they have reached and not answered. Reaching two at once
    asks once, about the later one: a person who has sent thirty CVs is not
    asked about the first.
    """
    sent = (await applications.cvs_per_hr(db, [scope.hr_user_id]))[scope.hr_user_id]
    reached = [milestone for milestone in RATING_MILESTONES if sent >= milestone]
    if not reached:
        return None
    answered = await repository.highest_milestone_rated(db, scope.hr_user_id)
    return reached[-1] if reached[-1] > answered else None


async def rate(
    db: AsyncSession,
    scope: Scope,
    mailer: Mailer,
    later: BackgroundTasks,
    settings: Settings,
    *,
    milestone: int,
    rating: int | None,
) -> None:
    """The faces, or `None` for a dismissed prompt. **Idempotent**: a milestone
    that is not due, already answered or not reached, is accepted and ignored,
    so a double click or a second tab is not an error on a thank-you."""
    if await rating_due(db, scope) != milestone:
        return
    feedback = await repository.insert(
        db,
        Feedback(
            hr_user_id=scope.hr_user_id,
            kind=FeedbackKind.RATING,
            topic=FeedbackTopic.EXPERIENCE,
            rating=rating,
            milestone=milestone,
        ),
    )
    # A dismissal is kept, so the prompt does not come back, and not emailed.
    if rating is not None:
        await _email_as_hr(db, scope.hr_user_id, mailer, later, settings, feedback)


async def contact(
    db: AsyncSession,
    client: Redis,
    mailer: Mailer,
    later: BackgroundTasks,
    settings: Settings,
    ip: str,
    *,
    hr_user_id: UUID | None,
    topic: FeedbackTopic,
    name: str | None,
    email: str | None,
    message: str,
    interview_token: str | None,
    page: str | None,
) -> None:
    """A message from the contact page, or a candidate's report from a call.

    Open to anybody, so limited per address. `interview_token` is turned into
    the interview's id and not kept: it is the candidate's only credential.
    """
    if topic not in CONTACT_TOPICS:
        raise UnprocessableError("That is not something this form is for.")

    key = f"feedback:contact:ip:{ip}"
    await rate_limit.check(client, key, CONTACT_PER_IP, "feedback_contact")
    await rate_limit.count(client, key, CONTACT_WINDOW)

    subject_id = None
    if interview_token and topic == FeedbackTopic.INTERVIEW_CALL:
        subject_id = await interviews.id_for_link(db, interview_token)

    feedback = await repository.insert(
        db,
        Feedback(
            hr_user_id=hr_user_id,
            kind=FeedbackKind.CONTACT,
            topic=topic,
            subject_id=subject_id,
            message=message,
            contact_name=name,
            contact_email=email,
            page=page,
        ),
    )
    if settings.feedback_inbox:
        later.add_task(
            _deliver,
            _sender(mailer, settings.feedback_inbox, feedback, name, email, settings),
        )


async def _email_as_hr(
    db: AsyncSession,
    hr_user_id: UUID,
    mailer: Mailer,
    later: BackgroundTasks,
    settings: Settings,
    feedback: Feedback,
) -> None:
    if not settings.feedback_inbox:
        return
    profile = await hr_users.profile_for(db, hr_user_id)
    name = profile.name if profile else None
    email = profile.email if profile else None
    later.add_task(
        _deliver, _sender(mailer, settings.feedback_inbox, feedback, name, email, settings)
    )


def _sender(
    mailer: Mailer,
    inbox: str,
    feedback: Feedback,
    name: str | None,
    email: str | None,
    settings: Settings,
) -> Callable[[], Awaitable[None]]:
    """The send, built now while the row is still in hand, run after the commit."""
    subject, text = compose(feedback, name=name, email=email, environment=settings.app_env)

    async def send() -> None:
        await mailer.send_feedback(inbox=inbox, subject=subject, text=text, reply_to=email)

    return send


def compose(
    feedback: Feedback, *, name: str | None, email: str | None, environment: str
) -> tuple[str, str]:
    """The subject and the plain-text body of the email to the inbox."""
    topic = _TOPIC_WORDS[FeedbackTopic(feedback.topic)]
    if feedback.kind == FeedbackKind.RATING:
        headline = f"Rating: {_FACES.get(feedback.rating or 0, 'none')}"
    elif feedback.kind == FeedbackKind.REPORT:
        headline = f"Report: {topic}"
    else:
        headline = f"Contact: {topic}"
    subject = f"[HR Mitra {environment}] {headline}"

    lines = [headline, ""]
    who = " ".join(part for part in (name, f"<{email}>" if email else None) if part)
    lines.append(f"From: {who or 'not given'}")
    if feedback.hr_user_id:
        lines.append(f"HR account: {feedback.hr_user_id}")
    if feedback.kind == FeedbackKind.RATING:
        lines.append(f"Asked after: {feedback.milestone} CVs")
    if feedback.subject_id:
        lines.append(f"About: {feedback.subject_id}")
    if feedback.page:
        lines.append(f"Page: {feedback.page}")
    if feedback.reason:
        lines.append(f"Reason: {feedback.reason}")
    if feedback.message:
        lines += ["", feedback.message]
    return subject, "\n".join(lines) + "\n"


async def _deliver(send: Callable[[], Awaitable[None]]) -> None:
    """After the commit. A failed send is logged and counted by the mailer; the
    row is already kept, so nothing anybody said is lost."""
    try:
        await send()
    except MailerError as exc:
        logger.warning(
            "a feedback email did not go out",
            extra={"event": "feedback.email_failed", "err": str(exc)},
        )
