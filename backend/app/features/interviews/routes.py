import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from app.core.config import Settings, app_settings
from app.core.db import after_commit, db_session
from app.core.errors import UnprocessableError
from app.core.http import client_ip
from app.core.llm import Llm
from app.core.mailer import MailerDep
from app.core.openapi import problems
from app.core.ownership import CallerScope
from app.core.queue import Queue
from app.core.redis import redis_client
from app.core.storage import Store
from app.core.voice import Voice
from app.features.interviews import names, service
from app.features.interviews.listener import Listeners
from app.features.interviews.resource import (
    CallRequest,
    CallResponse,
    InterviewResponse,
    PublicInterviewResponse,
    StartRequest,
    StartResponse,
)

Session = Annotated[AsyncSession, Depends(db_session)]
RedisClient = Annotated[Redis, Depends(redis_client)]
AppSettings = Annotated[Settings, Depends(app_settings)]

# The HR's: one candidate's interview, on the candidate page.
router = APIRouter(prefix="/applications/{application_id}/interview", tags=["interviews"])
# The candidate's: the link's page. No account and no session, the token in
# the path is the only credential, and it opens one interview.
public_router = APIRouter(prefix="/interviews", tags=["interviews"])


@router.get("", responses=problems(401, 404, 422))
async def get_interview(scope: CallerScope, application_id: UUID) -> InterviewResponse | None:
    """The candidate's newest interview, or null when none has been sent."""
    interview = await service.latest_for(scope, application_id)
    return InterviewResponse.of(interview) if interview else None


@router.post(
    "", status_code=status.HTTP_201_CREATED, responses=problems(401, 403, 404, 409, 422, 429)
)
async def resend_interview(
    db: Session,
    scope: CallerScope,
    client: RedisClient,
    mailer: MailerDep,
    llm: Llm,
    settings: AppSettings,
    request: Request,
    application_id: UUID,
) -> InterviewResponse:
    """Send the candidate a new link; the old one stops working. For an email
    that never arrived, or a link that ran out. 409 for a candidate who is not
    in the telephonic round, or has no email address; 403 past the free
    plan's AI phone screens; 429 past the resend limit."""
    interview = await service.resend(
        db, scope, client, mailer, llm, settings, client_ip(request), application_id
    )
    return InterviewResponse.of(interview)


@router.get("/recording", responses=problems(401, 404, 422))
async def get_recording(
    db: Session, scope: CallerScope, store: Store, request: Request, application_id: UUID
) -> Response:
    """The call's recording, streamed through the API rather than handed out as
    a bucket URL: the page plays it from its own origin, and every play is
    audit-logged. About two megabytes for ten minutes."""
    audio, content_type = await service.recording_of(
        db, scope, store, client_ip(request), application_id
    )
    return Response(content=audio, media_type=content_type, headers={"Cache-Control": "no-store"})


@router.get("/photos/{index}", responses=problems(401, 404, 422))
async def get_photo(
    db: Session,
    scope: CallerScope,
    store: Store,
    request: Request,
    application_id: UUID,
    index: int,
) -> Response:
    """One camera photo from the candidate's calls, by its place in
    `photoCount`, streamed through the API as the recording is, and every view
    audit-logged."""
    image = await service.photo_of(db, scope, store, client_ip(request), application_id, index)
    return Response(
        content=image, media_type=service.PHOTO_TYPE, headers={"Cache-Control": "no-store"}
    )


@public_router.get("/{token}", responses=problems(404, 422, 429))
async def get_public_interview(
    db: Session, client: RedisClient, settings: AppSettings, request: Request, token: str
) -> PublicInterviewResponse:
    """What the link's page shows: who the interview is for and with, and
    whether the link still works (INVITED) or why it does not."""
    view = await service.public_view(db, client, settings, client_ip(request), token)
    return PublicInterviewResponse.of(view)


@public_router.post("/{token}/start", responses=problems(404, 409, 422, 429, 503))
async def start_interview(
    db: Session,
    client: RedisClient,
    llm: Llm,
    settings: AppSettings,
    request: Request,
    token: str,
    body: StartRequest,
) -> StartResponse:
    """Consent, and the script for one attempt. Every attempt starts from the
    first question, and a restart after a call asks new technical ones; the
    link is used up only by a completed interview. The call itself is opened
    by `POST /{token}/call`."""
    if not body.consent:
        raise UnprocessableError("The interview needs your consent to start.")
    started = await service.start(db, client, llm, settings, client_ip(request), token)
    return StartResponse.of(started)


@public_router.post("/{token}/call", responses=problems(404, 409, 422, 429, 503))
async def open_interview_call(
    db: Session,
    client: RedisClient,
    voice: Voice,
    settings: AppSettings,
    listeners: Listeners,
    request: Request,
    token: str,
    body: CallRequest,
) -> CallResponse:
    """The page's WebRTC offer in, OpenAI's answer out: **the server opens the
    call**, with its own key, once per started attempt, and then listens to it
    (`listener.py`), which is what the interview is scored from. 409 for an
    attempt that is not started or already connected."""
    opened = await service.open_call(
        db, client, voice, settings, client_ip(request), token, body.sdp
    )
    # After the commit, so the row naming the call is there to store onto.
    after_commit(request).add_task(listeners.listen, opened)
    return CallResponse(answer_sdp=opened.answer_sdp)


# Written out, since the body is read by hand below rather than declared.
_RECORDING_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["call", "microphone", "question_marks"],
                    "properties": {
                        "call": {"type": "string", "format": "binary"},
                        "microphone": {"type": "string", "format": "binary"},
                        "question_marks": {
                            "type": "string",
                            "description": "JSON: ms into the call each question began",
                        },
                    },
                }
            }
        },
    }
}


@public_router.post(
    "/{token}/recording",
    status_code=status.HTTP_202_ACCEPTED,
    responses=problems(404, 409, 413, 422, 429),
    openapi_extra=_RECORDING_BODY,
)
async def finish_interview(
    db: Session,
    client: RedisClient,
    store: Store,
    queue: Queue,
    request: Request,
    token: str,
) -> Response:
    """The completed call: `call` (both voices), `microphone` (the
    candidate's alone) and `question_marks`, as multipart. 202: it is kept now
    and scored on the worker, and the HR is emailed when that is done.

    **The body is parsed here, after the link is checked**, not declared as
    parameters: FastAPI reads declared files before the function runs, so a
    made-up token would have its whole upload received and spooled before
    being refused. 413 is a body over the request limit
    (`app/core/request_limits.py`); a recording over its own cap is a 422.
    """
    await service.admit_recording(db, client, client_ip(request), token)
    async with request.form(max_files=2, max_fields=1) as form:
        call, microphone = form.get("call"), form.get("microphone")
        question_marks = form.get("question_marks")
        if not isinstance(call, UploadFile) or not isinstance(microphone, UploadFile):
            raise UnprocessableError("Both recordings of the call are needed.")
        if not isinstance(question_marks, str):
            raise UnprocessableError("The question timings are missing.")
        try:
            marks = [int(value) for value in json.loads(question_marks)]
        except (ValueError, TypeError):
            raise UnprocessableError("The question timings are not a list of numbers.") from None

        interview = await service.finish(
            db,
            store,
            token,
            call=await _bounded(call),
            microphone=await _bounded(microphone),
            question_marks=marks,
        )
    queue.enqueue(
        names.SCORE_TASK,
        labels={names.INTERVIEW_LABEL: str(interview.id)},
        interview_id=str(interview.id),
        hr_user_id=str(interview.hr_user_id),
    )
    return Response(status_code=status.HTTP_202_ACCEPTED)


_PHOTO_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["photo"],
                    "properties": {"photo": {"type": "string", "format": "binary"}},
                }
            }
        },
    }
}


@public_router.post(
    "/{token}/photo",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=problems(404, 409, 413, 422, 429),
    openapi_extra=_PHOTO_BODY,
)
async def add_interview_photo(
    db: Session,
    client: RedisClient,
    store: Store,
    settings: AppSettings,
    request: Request,
    token: str,
) -> Response:
    """One camera photo from the call under way, as multipart `photo`, with
    the candidate's consent (2026-09-29). Best effort on the page: a candidate
    with no camera, or who turned it down, has the interview all the same, and
    the HR is told the camera was off. 409 outside the attempt's call or past
    its few photos.

    Parsed after the link is checked, for the reason `finish_interview` is."""
    await service.admit_photo(db, client, client_ip(request), token)
    async with request.form(max_files=1, max_fields=0) as form:
        photo = form.get("photo")
        if not isinstance(photo, UploadFile):
            raise UnprocessableError("The photo is missing.")
        data = await photo.read(service.MAX_PHOTO_BYTES + 1)
        await service.add_photo(
            db, store, settings, token, service.Upload(data, photo.content_type or "")
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _bounded(file: UploadFile) -> service.Upload:
    """One recording, read to **one byte past the cap and no further**. That is
    enough for `finish` to refuse a file over `MAX_RECORDING_BYTES`, without a
    fifty-megabyte part ever being held in memory to find that out."""
    data = await file.read(service.MAX_RECORDING_BYTES + 1)
    return service.Upload(data, file.content_type or "")
