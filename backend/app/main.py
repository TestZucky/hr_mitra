from fastapi import FastAPI

from app.core.config import Settings, load_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. Run with `uvicorn app.main:create_app --factory`.

    Settings are loaded here rather than at import time so that an invalid
    environment stops the process at startup with a readable message.
    """
    settings = settings or load_settings()

    return FastAPI(
        title="HR Mitra API",
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
