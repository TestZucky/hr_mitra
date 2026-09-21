import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import Settings, load_settings
from app.core.error_handlers import UnhandledErrorMiddleware, register_error_handlers
from app.core.health import router as health_router
from app.core.logs import configure_logging
from app.core.request_logging import RequestLoggingMiddleware

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("service started", extra={"event": "service.started"})
    yield
    # Runs after in-flight requests have drained. Close connection pools here.
    logger.info("service stopped", extra={"event": "service.stopped"})


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. Run with `uvicorn app.main:create_app --factory`.

    Settings are loaded here rather than at import time so that an invalid
    environment stops the process at startup with a readable message.
    """
    settings = settings or load_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="HR Mitra API",
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.readiness_checks = {}
    app.include_router(health_router)
    register_error_handlers(app)
    # The middleware added last runs first: request logging wraps the error handling.
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(RequestLoggingMiddleware)
    return app
