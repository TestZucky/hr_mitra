"""The `/auth` endpoints. Wiring only, no rules live here."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, app_settings
from app.core.db import after_commit, db_session, session_factory
from app.core.errors import UnauthenticatedError
from app.core.http import client_ip
from app.core.mailer import Mailer, mailer_of
from app.core.openapi import problems
from app.core.ownership import CallerId
from app.core.redis import redis_client
from app.core.turnstile import HumanCheckDep, require_human
from app.features.admin.service import is_owner
from app.features.auth import service
from app.features.auth.resource import (
    Countries,
    CurrentUser,
    LoginChallenge,
    LoginRequest,
    PasswordChange,
    PasswordResetConfirmation,
    PasswordResetRequest,
    PasswordRules,
    ProfileChanges,
    RegisterRequest,
    ResendVerificationRequest,
    SessionState,
    SignInCodeRequest,
    VerifyRequest,
    clear_session_cookie,
    device_token,
    session_token,
    set_device_cookie,
    set_session_cookie,
)
from app.features.hr_users import service as hr_users
from app.features.sessions import service as sessions

router = APIRouter(prefix="/auth", tags=["auth"])

Session = Annotated[AsyncSession, Depends(db_session)]
RedisClient = Annotated[Redis, Depends(redis_client)]
SessionFactory = Annotated[async_sessionmaker[AsyncSession], Depends(session_factory)]
AppSettings = Annotated[Settings, Depends(app_settings)]


@router.post(
    "/register",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    responses=problems(409, 422, 429, 503),
)
async def register(
    db: Session,
    client: RedisClient,
    session_factory: SessionFactory,
    settings: AppSettings,
    mailer: Annotated[Mailer, Depends(mailer_of)],
    human_check: HumanCheckDep,
    request: Request,
    body: RegisterRequest,
) -> Response:
    """Start signing up an HR: a code goes to the address. **No account is
    made until the code comes back** to `POST /auth/verify`, with the password.

    **409 `ACCOUNT_EXISTS`** when the address already has an account, and
    nothing is sent: said plainly so the person signs in instead (decided
    2026-09-28).
    """
    await require_human(human_check, body.turnstile_token, ip=client_ip(request))
    # The name, password and company are checked here, so the form hears about
    # a weak password before the code step, and sent again with the code:
    # nothing is stored until the address is confirmed (`POST /auth/verify`).
    await service.sign_up(
        db,
        client,
        session_factory,
        mailer,
        after_commit(request),
        client_ip(request),
        body.email,
        settings.signup_max_attempts,
        settings.auth_email_daily_cap,
    )
    # An explicit empty response: returning `None` from a 202 serialises the
    # body as `null`, and 202, unlike 204, is allowed to carry one.
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.get("/password-rules")
async def password_rules() -> PasswordRules:
    """What a new password must have, in the words the signup form shows.

    Unauthenticated, it is on the signup page, before anybody has an account.
    Served rather than written out in the client so the checklist somebody
    reads and the rule the server applies are the same list (`hr_users.passwords`).
    """
    return PasswordRules.current()


@router.get("/countries")
async def countries() -> Countries:
    """Every country an HR can say they are in, and whether the app can be
    used from it yet, for the signup form (2026-10-11). Unauthenticated, like
    the password rules: it is on the signup page."""
    return Countries.current()


@router.post("/verify", status_code=status.HTTP_204_NO_CONTENT, responses=problems(422, 429, 503))
async def verify(
    db: Session,
    client: RedisClient,
    settings: AppSettings,
    mailer: Annotated[Mailer, Depends(mailer_of)],
    request: Request,
    body: VerifyRequest,
) -> None:
    """Confirm an address from the six-digit code emailed to it, and make the
    account with the password sent alongside (D4, revised 2026-09-27).

    Not authenticated: whoever has the code is whoever received the email,
    which is the whole proof being collected. **422 `INVALID_CODE` for every
    way of failing**, wrong, expired, used, or an address nobody has, and
    wrong codes count against the caller like wrong passwords (429 after too
    many). `POST /auth/resend-verification` sends a new code.
    """
    await service.verify(
        db,
        client,
        client_ip(request),
        body.email,
        body.code,
        mailer=mailer,
        later=after_commit(request),
        settings=settings,
        password=body.password,
        name=body.name,
        company_name=body.company_name,
        country=body.country,
    )


@router.post(
    "/login",
    status_code=status.HTTP_204_NO_CONTENT,
    # The 202's body is returned directly; the 204 has none to describe.
    response_model=None,
    responses={
        **problems(401, 403, 422, 429, 503),
        202: {"model": LoginChallenge, "description": "A sign-in code has been emailed"},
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
    one reachable by somebody who already knows the password, so it gives
    nothing away. `POST /auth/resend-verification` takes the address they just
    typed and puts a new code in their inbox.

    **202 with a `challengeId`, and no cookie, for an owner** (T41a, D22) **and
    on a browser not remembered for this account** (2026-10-05): the password
    was right and a six-digit code has been emailed. The session opens at
    `POST /auth/login/code`. 503 when the code could not be sent.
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
        device_token=device_token(request),
        new_device_code=settings.new_device_code,
    )
    if isinstance(outcome, service.CodeSent):
        challenge = LoginChallenge(
            challenge_id=outcome.challenge_id, can_remember=outcome.can_remember
        )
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
    """The second half of a sign-in that took a code (D22): the emailed code
    opens the session, and `remember` sets a cookie that trusts this browser
    for 30 days. **401 for a code that is wrong, expired, used or unknown**, one
    answer, counted against the address like a wrong password; a challenge
    takes five wrong codes before it is gone."""
    accepted = await service.complete_sign_in(
        db,
        client,
        sessions_factory,
        client_ip(request),
        body.challenge_id,
        body.code,
        remember=body.remember,
    )
    set_session_cookie(response, accepted.token)
    if accepted.device_token is not None:
        set_device_cookie(response, accepted.device_token)


async def identify_caller(request: Request, db: Session) -> None:
    """Turn the session cookie into `request.state.hr_user_id`, or leave it unset.
    `request.state.second_factor` comes with it, for `/admin` (D22).

    Everything downstream, `CallerId`, `CallerScope` and so every owned query,
    reads that one attribute, which is why this is the only place a cookie
    becomes an identity.

    A dependency rather than middleware so that it shares the request's own
    database session instead of opening a second one, and so that a route
    which needs no caller pays nothing. It is applied per router in
    `app/main.py`; **a router wired up without it has no caller and answers
    401**, which is the safe way to get it wrong.

    It never refuses. An absent, unknown, expired or revoked cookie all just
    leave the caller unset, and it is the endpoint that decides whether that
    matters, `POST /auth/logout` does not care, `GET /auth/me` does.
    """
    token = session_token(request)
    if token is None:
        return
    caller = await sessions.authenticate(db, token)
    if caller is not None:
        request.state.hr_user_id = caller.hr_user_id
        request.state.second_factor = caller.second_factor


@router.get("/me", responses=problems(401))
async def me(db: Session, settings: AppSettings, hr_user_id: CallerId) -> CurrentUser:
    """The signed-in HR. 401 when there is no live session behind the cookie."""
    profile = await hr_users.profile_for(db, hr_user_id)
    if profile is None:
        # The account went while the session was open. Cascades make this
        # unreachable; it reads as signed out rather than as a crash anyway.
        raise UnauthenticatedError("Sign in to continue.")
    return CurrentUser.of(profile, is_owner=is_owner(settings, profile.email))


@router.get("/session")
async def current_session(db: Session, settings: AppSettings, request: Request) -> SessionState:
    """Who is signed in, or `user: null` when nobody is. Never a 401.

    What the app asks on load to restore a session. `GET /auth/me` answers the
    same question for a caller who must be signed in, and a signed-out visitor
    on the landing page is not a refusal worth a red line in the network tab.
    """
    hr_user_id = getattr(request.state, "hr_user_id", None)
    profile = None if hr_user_id is None else await hr_users.profile_for(db, hr_user_id)
    if profile is None:
        return SessionState(user=None)
    return SessionState(user=CurrentUser.of(profile, is_owner=is_owner(settings, profile.email)))


@router.patch("/me", responses=problems(401, 422))
async def update_me(
    db: Session, settings: AppSettings, hr_user_id: CallerId, request: Request, body: ProfileChanges
) -> CurrentUser:
    """Change the signed-in HR's own name or company.

    `PATCH` and not `PUT`: the body is the fields somebody edited, and the
    account has more on it than a form may touch, the address is the login and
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
    human_check: HumanCheckDep,
    request: Request,
    body: ResendVerificationRequest | None = None,
) -> Response:
    """Send a new confirmation code, replacing the old one.

    **Works with or without a session.** A signed-in HR sends no body and the
    address comes from their session, there is nothing to mistype and nobody
    to enumerate. Somebody whose sign-in was refused for an unconfirmed address
    has no session yet, so they send the address they just typed; that path
    answers 202 whatever it turns out to be, which is the same reason
    `/register` does.

    202 whether a code was sent, the address was already confirmed, or nobody
    has it, so the screen has one answer to handle rather than three that mean
    the same to the person reading it.
    """
    hr_user_id = getattr(request.state, "hr_user_id", None)
    # Only a caller with no session types an address, so only they are asked.
    if hr_user_id is None:
        await require_human(
            human_check, body.turnstile_token if body else None, ip=client_ip(request)
        )
    await service.resend_verification(
        db,
        client,
        mailer,
        after_commit(request),
        client_ip(request),
        daily_email_cap=settings.auth_email_daily_cap,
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


@router.post(
    "/password-reset",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    responses=problems(404, 422, 429, 503),
)
async def request_password_reset(
    db: Session,
    client: RedisClient,
    settings: AppSettings,
    mailer: Annotated[Mailer, Depends(mailer_of)],
    human_check: HumanCheckDep,
    request: Request,
    body: PasswordResetRequest,
) -> Response:
    """ "Forgot password?": email a six-digit reset code to this address.

    202 with no body; **404 `NO_ACCOUNT`** when nobody has the address, said
    plainly (decided 2026-09-28).
    """
    await require_human(human_check, body.turnstile_token, ip=client_ip(request))
    await service.request_password_reset(
        db,
        client,
        mailer,
        after_commit(request),
        client_ip(request),
        body.email,
        settings.auth_email_daily_cap,
    )
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.post(
    "/password-reset/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=problems(422, 429, 503),
)
async def confirm_password_reset(
    db: Session,
    client: RedisClient,
    settings: AppSettings,
    mailer: Annotated[Mailer, Depends(mailer_of)],
    request: Request,
    body: PasswordResetConfirmation,
) -> None:
    """Set a new password with the emailed reset code, and **sign the account
    out everywhere**. No session is opened: the page signs in with the new
    password, which also takes an owner through their second step.
    **422 `INVALID_CODE`** for every way the code can fail, counted like a
    wrong password.
    """
    await service.reset_password(
        db,
        client,
        mailer,
        after_commit(request),
        settings,
        client_ip(request),
        body.email,
        body.code,
        body.password,
    )


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT, responses=problems(401, 422, 429))
async def change_password(
    db: Session,
    client: RedisClient,
    session_factory: SessionFactory,
    settings: AppSettings,
    mailer: Annotated[Mailer, Depends(mailer_of)],
    hr_user_id: CallerId,
    request: Request,
    body: PasswordChange,
) -> None:
    """Change the signed-in HR's password. The current one is required, and
    **every other session is ended**; this one stays, and the HR is emailed
    that it changed. 422 with a `currentPassword` field error when the current
    password is wrong, or a `newPassword` one when it is the same as before;
    **429** once five wrong ones from this address have locked it out of the
    account for fifteen minutes.
    """
    await service.change_password(
        db,
        client,
        session_factory,
        mailer,
        after_commit(request),
        settings,
        client_ip(request),
        hr_user_id,
        session_token(request),
        body.current_password,
        body.new_password,
    )
