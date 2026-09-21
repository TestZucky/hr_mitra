import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Literal

from fastapi import APIRouter, FastAPI, Request, Response
from pydantic import BaseModel

logger = logging.getLogger(__name__)

HEALTH_PATH_PREFIX = "/health"
READINESS_CHECK_TIMEOUT_SECONDS = 2.0

# Returns when the dependency is usable, raises when it is not.
ReadinessCheck = Callable[[], Awaitable[None]]

router = APIRouter(prefix=HEALTH_PATH_PREFIX, tags=["health"])


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: Literal["ok", "unavailable"]
    checks: dict[str, Literal["ok", "failed"]]


def add_readiness_check(app: FastAPI, name: str, check: ReadinessCheck) -> None:
    """Make `/health/ready` depend on `check`. For dependencies the API cannot serve without."""
    app.state.readiness_checks[name] = check


@router.get("/live")
async def live() -> Liveness:
    """Is the process responsive? Checks no dependencies: a database blip must not restart us."""
    return Liveness()


@router.get("/ready")
async def ready(request: Request, response: Response) -> Readiness:
    """Can this instance take traffic? Reports which checks failed, never why — that is logged."""
    checks: dict[str, ReadinessCheck] = request.app.state.readiness_checks
    passed = await asyncio.gather(*(_passes(name, check) for name, check in checks.items()))
    if not all(passed):
        response.status_code = 503
    return Readiness(
        status="ok" if all(passed) else "unavailable",
        checks={name: "ok" if ok else "failed" for name, ok in zip(checks, passed, strict=True)},
    )


async def _passes(name: str, check: ReadinessCheck) -> bool:
    try:
        async with asyncio.timeout(READINESS_CHECK_TIMEOUT_SECONDS):
            await check()
    except Exception:
        # Whatever went wrong, the answer is the same: not ready.
        logger.warning(
            "readiness check failed",
            extra={"event": "health.check_failed", "check": name},
            exc_info=True,
        )
        return False
    return True
