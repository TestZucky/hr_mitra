"""The `/feedback` endpoints. Wiring only, no rules live here."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, app_settings
from app.core.db import after_commit, db_session
from app.core.http import client_ip
from app.core.mailer import MailerDep
from app.core.openapi import problems
from app.core.ownership import CallerScope
from app.core.redis import redis_client
from app.features.feedback import service
from app.features.feedback.resource import (
    ContactRequest,
    RatingPrompt,
    RatingRequest,
    ReportRequest,
)

Session = Annotated[AsyncSession, Depends(db_session)]
RedisClient = Annotated[Redis, Depends(redis_client)]
AppSettings = Annotated[Settings, Depends(app_settings)]

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post(
    "/reports",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=problems(401, 404, 422, 429),
)
async def report(
    db: Session,
    scope: CallerScope,
    client: RedisClient,
    mailer: MailerDep,
    settings: AppSettings,
    request: Request,
    body: ReportRequest,
) -> None:
    """Tell us something went wrong: a requirement read wrongly out of a job
    description, a CV's details, a screening, the pre-screen questions, an
    interview's result, or anything else (`GENERAL`). `subjectId` names the
    opening (`JOB_EXTRACTION`) or the application (the rest); 404 when it is
    not the caller's."""
    await service.report(
        db,
        scope,
        client,
        mailer,
        after_commit(request),
        settings,
        client_ip(request),
        topic=body.topic,
        subject_id=body.subject_id,
        reason=body.reason,
        message=body.message,
        page=body.page,
    )


@router.get("/rating-prompt", responses=problems(401))
async def rating_prompt(db: Session, scope: CallerScope) -> RatingPrompt:
    """Whether to ask for a rating now: the milestone (CVs sent) to ask about,
    or null. Each is asked once, and "not now" counts as an answer."""
    return RatingPrompt(milestone=await service.rating_due(db, scope))


@router.post("/ratings", status_code=status.HTTP_204_NO_CONTENT, responses=problems(401, 422))
async def rate(
    db: Session,
    scope: CallerScope,
    mailer: MailerDep,
    settings: AppSettings,
    request: Request,
    body: RatingRequest,
) -> None:
    """The faces for a milestone, or `rating: null` for "not now". A milestone
    that is not due is accepted and ignored."""
    await service.rate(
        db,
        scope,
        mailer,
        after_commit(request),
        settings,
        milestone=body.milestone,
        rating=body.rating,
    )


@router.post(
    "/contact",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    responses=problems(422, 429, 503),
)
async def contact(
    db: Session,
    client: RedisClient,
    mailer: MailerDep,
    settings: AppSettings,
    request: Request,
    body: ContactRequest,
) -> Response:
    """The contact page's form, and a candidate's report from an interview
    call. No account needed, and limited per address. Signed in, the message
    is tied to the account, so a reply needs no address typed."""
    await service.contact(
        db,
        client,
        mailer,
        after_commit(request),
        settings,
        client_ip(request),
        hr_user_id=getattr(request.state, "hr_user_id", None),
        topic=body.topic,
        name=body.name,
        email=body.email,
        message=body.message,
        interview_token=body.interview_token,
        page=body.page,
    )
    return Response(status_code=status.HTTP_202_ACCEPTED)
