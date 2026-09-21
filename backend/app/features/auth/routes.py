"""The `/auth` endpoints. Wiring only — no rules live here."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import db_session
from app.core.redis import redis_client
from app.features.auth import service
from app.features.auth.resource import LoginRequest, client_ip, set_session_cookie

router = APIRouter(prefix="/auth", tags=["auth"])

Session = Annotated[AsyncSession, Depends(db_session)]
RedisClient = Annotated[Redis, Depends(redis_client)]


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
async def login(
    db: Session,
    client: RedisClient,
    request: Request,
    body: LoginRequest,
    response: Response,
) -> None:
    """Exchange an email and password for a session cookie.

    No body comes back: the cookie *is* the result, and who the caller now is
    has one representation, at `GET /auth/me`. A wrong password, an unknown
    address and an account without a password are one 401 with one message,
    and too many of those from one address is a 429 with `Retry-After`.
    """
    token = await service.sign_in(db, client, client_ip(request), body.email, body.password)
    set_session_cookie(response, token)
