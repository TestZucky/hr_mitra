from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, app_settings
from app.core.db import db_session
from app.core.openapi import problems
from app.core.ownership import CallerScope
from app.features.free_plan import service
from app.features.free_plan.resource import FreePlanResponse

Session = Annotated[AsyncSession, Depends(db_session)]
AppSettings = Annotated[Settings, Depends(app_settings)]

router = APIRouter(prefix="/free-plan", tags=["free-plan"])


@router.get("", responses=problems(401))
async def get_free_plan(db: Session, scope: CallerScope, settings: AppSettings) -> FreePlanResponse:
    """How many CVs, openings and AI phone screens the HR has used, of how many
    the free plan allows. Past a limit a CV batch or a new opening is refused,
    and a candidate reaches the telephonic round with no call."""
    return FreePlanResponse.of(await service.of(db, scope, settings))
