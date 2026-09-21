"""Production entrypoint: `python -m app`. For development use `uvicorn --reload` (see README)."""

import uvicorn

from app.core.config import ConfigurationError, load_settings

# On SIGTERM uvicorn stops accepting connections and lets in-flight requests finish. Bound that
# wait so we exit cleanly before an orchestrator's kill deadline (Kubernetes' default is 30s).
SHUTDOWN_GRACE_SECONDS = 25


def main() -> None:
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from None

    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        timeout_graceful_shutdown=SHUTDOWN_GRACE_SECONDS,
        access_log=False,  # RequestLoggingMiddleware writes the access line
    )


if __name__ == "__main__":
    main()
