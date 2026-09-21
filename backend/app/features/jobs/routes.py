"""The `/jobs` endpoints. Wiring only — no rules live here."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import db_session
from app.core.http import client_ip
from app.core.ownership import CallerScope
from app.features.jobs import service
from app.features.jobs.resource import JobResponse, NewJob

router = APIRouter(prefix="/jobs", tags=["jobs"])

Session = Annotated[AsyncSession, Depends(db_session)]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_job(
    db: Session, scope: CallerScope, request: Request, response: Response, body: NewJob
) -> JobResponse:
    """Open a job, as a draft.

    `scope` rather than a session alone: it carries the caller, and it is what
    stamps the new row with an owner — the request body has no say in whose
    job this is.
    """
    job = await service.create(
        db,
        scope,
        client_ip(request),
        title=body.title,
        description=body.description,
        department=body.department,
        location=body.location,
        salary_min_lpa=body.salary_min_lpa,
        salary_max_lpa=body.salary_max_lpa,
        experience=body.experience,
        notice_period=body.notice_period,
    )
    # The canonical URL of what was just made. `GET` on it arrives with
    # T08.2; the address is the resource's either way.
    response.headers["Location"] = f"{router.prefix}/{job.id}"
    return JobResponse.of(job)


@router.get("/{job_id}")
async def read_job(scope: CallerScope, job_id: UUID) -> JobResponse:
    """One job of the caller's. 404 for anybody else's, and for one that was
    never created — the two are deliberately the same answer."""
    return JobResponse.of(await service.get(scope, job_id))
