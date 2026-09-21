"""The `/auth` endpoints. Wiring only — no rules live here."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import db_session
from app.features.auth import service
from app.features.auth.resource import LoginRequest, set_session_cookie

router = APIRouter(prefix="/auth", tags=["auth"])

Session = Annotated[AsyncSession, Depends(db_session)]


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
async def login(db: Session, body: LoginRequest, response: Response) -> None:
    """Exchange an email and password for a session cookie.

    No body comes back: the cookie *is* the result, and who the caller now is
    has one representation, at `GET /auth/me`. A wrong password, an unknown
    address and an account without a password are one 401 with one message.
    """
    set_session_cookie(response, await service.sign_in(db, body.email, body.password))
