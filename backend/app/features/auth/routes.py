"""The `/auth` endpoints. Wiring only — no rules live here."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, app_settings
from app.core.db import db_session, session_factory
from app.core.errors import UnauthenticatedError
from app.core.http import client_ip
from app.core.openapi import problems
from app.core.ownership import CallerId
from app.core.redis import redis_client
from app.features.admin.service import is_owner
from app.features.auth import service, tokens
from app.features.auth.mailer import Mailer
from app.features.auth.resource import (
    CurrentUser,
    LoginChallenge,
    LoginRequest,
    PasswordRules,
    ProfileChanges,
    RegisterRequest,
    ResendVerificationRequest,
    SignInCodeRequest,
    VerifyRequest,
    clear_session_cookie,
    session_token,
    set_session_cookie,
)
from app.features.hr_users import service as hr_users
from app.features.sessions import service as sessions

router = APIRouter(prefix="/auth", tags=["auth"])

Session = Annotated[AsyncSession, Depends(db_session)]
RedisClient = Annotated[Redis, Depends(redis_client)]
SessionFactory = Annotated[async_sessionmaker[AsyncSession], Depends(session_factory)]
AppSettings = Annotated[Settings, Depends(app_settings)]


async def mailer_of(request: Request) -> Mailer:
    """The instance's mailer, chosen at startup in `app/main.py`."""
    mailer: Mailer = request.app.state.mailer
    return mailer


def _verification(settings: Settings) -> tokens.Verification:
    return tokens.Verification(settings.secret_key, settings.public_base_url)


@router.post(
    "/register",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    responses=problems(422, 429, 503),
)
async def register(
    db: Session,
    client: RedisClient,
    settings: AppSettings,
    mailer: Annotated[Mailer, Depends(mailer_of)],
    request: Request,
    body: RegisterRequest,
) -> Response:
    """Register an HR.

    **202 whether or not an account was created**, and no body: telling the
    caller that an address is taken is telling them who has an account here.
    The HR finds out by email either way — T06.4b sends it.
    """
    await service.sign_up(
        db,
        client,
        mailer,
        _verification(settings),
        client_ip(request),
        body.name,
        body.email,
        body.password,
        settings.signup_max_attempts,
        company_name=body.company_name,
    )
    # An explicit empty response: returning `None` from a 202 serialises the
    # body as `null`, and 202 — unlike 204 — is allowed to carry one.
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.get("/password-rules")
async def password_rules() -> PasswordRules:
    """What a new password must have, in the words the signup form shows.

    Unauthenticated — it is on the signup page, before anybody has an account.
    Served rather than written out in the client so the checklist somebody
    reads and the rule the server applies are the same list (`hr_users.passwords`).
    """
    return PasswordRules.current()


@router.post("/verify", status_code=status.HTTP_204_NO_CONTENT, responses=problems(422))
async def verify(db: Session, settings: AppSettings, body: VerifyRequest) -> None:
    """Confirm an address from the token in its link.

    Not authenticated: whoever holds the link is whoever received the email,
    which is the whole proof being collected. Verifying twice is a 204, since a
    link clicked again — or prefetched by a mail client — is not an error.
    """
    await service.verify(db, _verification(settings), body.token)


@router.post(
    "/login",
    status_code=status.HTTP_204_NO_CONTENT,
    # The 202's body is returned directly; the 204 has none to describe.
    response_model=None,
    responses={
        **problems(401, 403, 422, 429, 503),
        202: {"model": LoginChallenge, "description": "An owner's code has been emailed"},
    },
)
async def login(
    db: Session,
    client: RedisClient,
    sessions_factory: SessionFactory,
    settings: AppSettings,
    mailer: Annotated[Mailer, Depends(mailer_of)],
    request: Request,
    body: LoginRequest,
    response: Response,
) -> Response | None:
    """Exchange an email and password for a session cookie.

    No body comes back: the cookie *is* the result, and who the caller now is
    has one representation, at `GET /auth/me`. A wrong password, an unknown
    address and an account without a password are one 401 with one message,
    and too many of those from one address is a 429 with `Retry-After`.

    **403 `EMAIL_NOT_VERIFIED` for the right password against an unconfirmed
    address** (D4). The one refusal that says something specific, and the only
    one reachable by somebody who already knows the password — so it gives
    nothing away. `POST /auth/resend-verification` takes the address they just
    typed and puts the link back in their inbox.

    **202 with a `challengeId`, and no cookie, for an owner** (T41a, D22): the
    password was right and a six-digit code has been emailed. The session opens
    at `POST /auth/login/code`. 503 when the code could not be sent.
    """
    outcome = await service.sign_in(
        db,
        client,
        sessions_factory,
        client_ip(request),
        body.email,
        body.password,
        mailer=mailer,
        code_required=lambda email: is_owner(settings, email),
    )
    if isinstance(outcome, service.CodeSent):
        challenge = LoginChallenge(challenge_id=outcome.challenge_id)
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED, content=challenge.model_dump(by_alias=True)
        )
    set_session_cookie(response, outcome.token)
    return None


@router.post(
    "/login/code",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=problems(401, 422, 429, 503),
)
async def login_code(
    db: Session,
    client: RedisClient,
    sessions_factory: SessionFactory,
    request: Request,
    body: SignInCodeRequest,
    response: Response,
) -> None:
    """The second half of an owner's sign-in (D22): the emailed code opens the
    session. **401 for a code that is wrong, expired, used or unknown** — one
    answer — counted against the address like a wrong password; a challenge
    takes five wrong codes before it is gone."""
    token = await service.complete_sign_in(
        db, client, sessions_factory, client_ip(request), body.challenge_id, body.code
    )
    set_session_cookie(response, token)


async def identify_caller(request: Request, db: Session) -> None:
    """Turn the session cookie into `request.state.hr_user_id`, or leave it unset.

    Everything downstream — `CallerId`, `CallerScope` and so every owned query
    — reads that one attribute, which is why this is the only place a cookie
    becomes an identity.

    A dependency rather than middleware so that it shares the request's own
    database session instead of opening a second one, and so that a route
    which needs no caller pays nothing. It is applied per router in
    `app/main.py`; **a router wired up without it has no caller and answers
    401**, which is the safe way to get it wrong.

    It never refuses. An absent, unknown, expired or revoked cookie all just
    leave the caller unset, and it is the endpoint that decides whether that
    matters — `POST /auth/logout` does not care, `GET /auth/me` does.
    """
    token = session_token(request)
    if token is None:
        return
    hr_user_id = await sessions.authenticate(db, token)
    if hr_user_id is not None:
        request.state.hr_user_id = hr_user_id


@router.get("/me", responses=problems(401))
async def me(db: Session, settings: AppSettings, hr_user_id: CallerId) -> CurrentUser:
    """The signed-in HR. 401 when there is no live session behind the cookie."""
    profile = await hr_users.profile_for(db, hr_user_id)
    if profile is None:
        # The account went while the session was open. Cascades make this
        # unreachable; it reads as signed out rather than as a crash anyway.
        raise UnauthenticatedError("Sign in to continue.")
    return CurrentUser.of(profile, is_owner=is_owner(settings, profile.email))


@router.patch("/me", responses=problems(401, 422))
async def update_me(
    db: Session, settings: AppSettings, hr_user_id: CallerId, request: Request, body: ProfileChanges
) -> CurrentUser:
    """Change the signed-in HR's own name or company.

    `PATCH` and not `PUT`: the body is the fields somebody edited, and the
    account has more on it than a form may touch — the address is the login and
    the verification is evidence, so neither is here. A field left out is left
    alone; an explicit `null` on `companyName` clears it, which is how an HR
    says they have left one.

    Answers with the whole profile, the same shape `GET /me` sends, so a client
    that has just saved does not need a second request to redraw the name in
    its own chrome.
    """
    profile = await service.update_profile(db, hr_user_id, client_ip(request), body.changes())
    return CurrentUser.of(profile, is_owner=is_owner(settings, profile.email))


@router.post(
    "/resend-verification",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    responses=problems(422, 429, 503),
)
async def resend_verification(
    db: Session,
    client: RedisClient,
    settings: AppSettings,
    mailer: Annotated[Mailer, Depends(mailer_of)],
    request: Request,
    body: ResendVerificationRequest | None = None,
) -> Response:
    """Send the verification link again.

    **Works with or without a session.** A signed-in HR sends no body and the
    address comes from their session — there is nothing to mistype and nobody
    to enumerate. Somebody whose sign-in was refused for an unconfirmed address
    has no session yet, so they send the address they just typed; that path
    answers 202 whatever it turns out to be, which is the same reason
    `/register` does.

    202 whether a link was sent, the address was already confirmed, or nobody
    has it — so the screen has one answer to handle rather than three that mean
    the same to the person reading it.
    """
    hr_user_id = getattr(request.state, "hr_user_id", None)
    await service.resend_verification(
        db,
        client,
        mailer,
        _verification(settings),
        client_ip(request),
        hr_user_id=hr_user_id,
        email=body.email if body else None,
    )
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(db: Session, request: Request, response: Response) -> None:
    """End the session on the server, then take the cookie back.

    Deliberately not gated on there being a caller, and deliberately silent
    about whether the token meant anything: signing out twice, or with a cookie
    that expired an hour ago, is a 204 either way. Anything else would be a way
    to ask the API whether a token is real. **What differs is the trail**, which
    records only a session that was really ended (T20a.1).
    """
    await service.sign_out(
        db,
        client_ip(request),
        session_token(request),
        # Set by `identify_caller` only when the cookie was live, which is
        # exactly when there is a sign-out worth recording.
        getattr(request.state, "hr_user_id", None),
    )
    clear_session_cookie(response)
