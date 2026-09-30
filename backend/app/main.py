import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings, load_settings
from app.core.db import (
    create_database_engine,
    create_session_factory,
    database_readiness_check,
)
from app.core.error_handlers import UnhandledErrorMiddleware, register_error_handlers
from app.core.error_reporting import init_error_reporting
from app.core.health import add_readiness_check
from app.core.health import router as health_router
from app.core.llm import LlmClient, create_llm_client
from app.core.logs import configure_logging
from app.core.mailer import Mailer, create_mailer
from app.core.metrics_routes import router as metrics_router
from app.core.openapi import describe_problems_correctly
from app.core.queue import create_broker
from app.core.redis import create_redis_client, redis_readiness_check
from app.core.request_limits import RequestSizeLimitMiddleware
from app.core.request_logging import RequestLoggingMiddleware
from app.core.security_headers import SecurityHeadersMiddleware
from app.core.storage import ObjectStore, create_object_store
from app.core.turnstile import HumanCheck, create_human_check
from app.core.voice import VoiceClient, create_voice_client
from app.features.admin.routes import router as admin_router
from app.features.applications.monitoring import watching
from app.features.applications.routes import application_router, candidate_router
from app.features.applications.routes import router as applications_router
from app.features.audit_logs.routes import router as audit_router
from app.features.auth.routes import identify_caller
from app.features.auth.routes import router as auth_router
from app.features.feedback.routes import router as feedback_router
from app.features.free_plan.routes import router as free_plan_router
from app.features.interviews.listener import CallListeners
from app.features.interviews.routes import public_router as public_interview_router
from app.features.interviews.routes import router as interview_router
from app.features.jobs.routes import router as jobs_router
from app.features.task_runs.middleware import TaskRunMiddleware

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Which environment this is belongs in the first line of the log: it is the
    # fastest way to catch a deploy that took the wrong configuration, and it is
    # what tells you whether the data you are looking at is real.
    logger.info(
        "service started",
        extra={"event": "service.started", "environment": app.state.app_env},
    )
    # An empty `OWNER_EMAILS` is nobody, never everybody (D19). Said out loud,
    # because otherwise the first sign of a mistyped variable is an owner
    # staring at a 404 and assuming the page is broken.
    if not app.state.settings.owner_emails:
        logger.info(
            "no owner configured, so /admin answers 404 to everyone",
            extra={"event": "admin.no_owner"},
        )
    # Watching the pipeline from outside it (T28.3). In the API rather than the
    # worker, because the worker is the thing being watched, a monitor that
    # dies with its subject reports nothing at the moment it matters most.
    async with watching(app.state.db_session_factory):
        yield
    # Any call still being listened to is cut and stored as LOST, so its
    # result goes to the HR rather than waiting on a line that is gone.
    await app.state.call_listeners.close()
    # Runs after in-flight requests have drained, so no session is cut short
    # and nothing is still trying to enqueue.
    #
    # **There is no matching `startup()`**, on purpose. The broker's is not a
    # connect, it declares the consumer group, which is the *worker's* job,
    # and it dials Redis to do it. Calling it here would make an instance fail
    # to boot when Redis blips, which is exactly what the lazy engine and the
    # lazy Redis client above are shaped to avoid. Publishing opens its own
    # connection on the first enqueue; readiness is what reports Redis down.
    await app.state.broker.shutdown()
    await app.state.db_engine.dispose()
    await app.state.redis.aclose()
    logger.info("service stopped", extra={"event": "service.stopped"})


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. Run with `uvicorn app.main:create_app --factory`.

    Settings are loaded here rather than at import time so that an invalid
    environment stops the process at startup with a readable message.
    """
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    # Every process reports its own errors: a crash in the worker is invisible
    # from the API's, and the worker is where the screening happens (T28.2).
    init_error_reporting(settings)

    app = FastAPI(
        title="HR Mitra API",
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.readiness_checks = {}
    app.state.app_env = settings.app_env
    app.state.settings = settings

    # Per app rather than module-level, so importing this module needs no valid
    # database configuration and each test gets its own pool. Building the
    # engine opens no connection, the first query does.
    engine = create_database_engine(str(settings.database_url))
    app.state.db_engine = engine
    app.state.db_session_factory = create_session_factory(engine)
    add_readiness_check(app, "database", database_readiness_check(engine))

    # Same story as the engine: building it opens nothing, the first command
    # does. Readiness covers it because login refuses rather than skipping the
    # rate limit when Redis is unreachable.
    redis = create_redis_client(str(settings.redis_url))
    app.state.redis = redis
    add_readiness_check(app, "redis", redis_readiness_check(redis))

    # What a request puts background work on (T11). This process only ever
    # publishes; the worker is a second process running the same image, and it
    # is the one that declares the consumer group. Building this opens nothing,
    # like the engine and the Redis client above, the first enqueue does.
    app.state.broker = create_broker(str(settings.redis_url))
    # Records each task as it is sent (T42.1); the worker records the rest.
    # Reads the session factory when it writes, not now, so a test that swaps
    # the factory is the one it writes through.
    app.state.broker.add_middlewares(TaskRunMiddleware(lambda: app.state.db_session_factory))

    # Chosen here, once, from configuration, never with an `if` further in.
    # Only the dev mailer exists, and `prod_violations()` refuses to boot prod
    # with it, so a fake can never reach a real inbox.
    mailer: Mailer = create_mailer(settings)
    app.state.mailer = mailer

    # Whether a signup came from a real browser (Turnstile), chosen the same
    # way: the real check in prod, none on a laptop. Opens nothing now.
    human_check: HumanCheck = create_human_check(settings)
    app.state.human_check = human_check

    # Built here for the same reason, and cheap for the same reason: the client
    # connects on its first upload, not now. Not a readiness check on purpose,
    # `app/core/storage.py` says why.
    object_store: ObjectStore = create_object_store(settings)
    app.state.object_store = object_store

    # The model, for the one thing a request asks of it directly: pre-screening
    # questions, written when the HR presses the button (they wait on them).
    # Everything else the model does happens on the worker. Building it opens
    # no connection, like everything above.
    llm: LlmClient = create_llm_client(settings)
    app.state.llm = llm

    # The candidate's interview (D21): opening the call from the browser's
    # offer, and the server's own line into each call while it lasts
    # (`interviews/listener.py`). The audio itself never passes through here.
    voice: VoiceClient = create_voice_client(settings)
    app.state.voice = voice
    app.state.call_listeners = CallListeners(voice, app.state.db_session_factory)

    # The published schema must describe the errors this API actually sends,
    # not FastAPI's defaults, see `app/core/openapi.py`.
    app.openapi = describe_problems_correctly(app)  # type: ignore[method-assign]

    app.include_router(health_router)
    # Not behind `identify_caller`: it has its own token and no notion of an HR.
    app.include_router(metrics_router)
    # Every router with an endpoint that needs to know who is calling gets
    # `identify_caller`; without it there is no caller and those endpoints
    # answer 401. Wired here, at the composition root, so that a feature does
    # not have to import another feature to be authenticated.
    app.include_router(auth_router, dependencies=[Depends(identify_caller)])
    app.include_router(audit_router, dependencies=[Depends(identify_caller)])
    app.include_router(jobs_router, dependencies=[Depends(identify_caller)])
    app.include_router(applications_router, dependencies=[Depends(identify_caller)])
    app.include_router(application_router, dependencies=[Depends(identify_caller)])
    app.include_router(candidate_router, dependencies=[Depends(identify_caller)])
    # Reads across every HR (T41), behind `require_owner` on the router itself.
    # `identify_caller` first, like the rest: without a caller it is a 404.
    app.include_router(admin_router, dependencies=[Depends(identify_caller)])
    # The HR's side of the interview, and the candidate's, whose link is their
    # only credential, so those endpoints ask for no caller at all.
    app.include_router(interview_router, dependencies=[Depends(identify_caller)])
    app.include_router(public_interview_router)
    # Reports and ratings need a caller; the contact form takes anybody, and
    # uses the caller when there is one.
    app.include_router(feedback_router, dependencies=[Depends(identify_caller)])
    app.include_router(free_plan_router, dependencies=[Depends(identify_caller)])
    register_error_handlers(app)
    # The middleware added last runs first, so this reads inside-out: the size
    # limit is nearest the app, wrapped by the error handling, wrapped by
    # request logging. That order is what gives a refused request a trace ID and
    # an access-log line, and turns a mistake in the size limit into a clean 500.
    app.add_middleware(RequestSizeLimitMiddleware)
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(RequestLoggingMiddleware)

    # The frontend can be served from a different origin than the API, a
    # different port locally, so without this a browser refuses every request
    # before sending it. An explicit list from configuration, never `*`:
    # `Settings` rejects that, because a wildcard cannot be combined with the
    # credentials every request here carries.
    #
    # **Added last, so it is the outermost of all of them.** Every layer above
    # writes responses of its own, a 413 from the size limit, a 500 from the
    # error handler, and a response without these headers is one the browser
    # discards and reports as a network failure. Inside them, those refusals
    # would reach the user as "something went wrong" instead of as the reason.
    #
    # The rest of the security headers and the CSP are below, added after this
    # so they wrap it. **D11 is still open**: the cookie survives this locally
    # because different ports are the same *site*, and will not be sent
    # cross-site in prod.
    if settings.cors_allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_allowed_origins,
            # The session cookie is the whole point; without this the browser
            # sends the request and then throws the response away.
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type"],
            # A cross-origin caller cannot see a response header unless it is
            # named here. The trace ID is what a support conversation needs, and
            # `Retry-After` is the difference between telling somebody who is
            # rate-limited to wait five minutes and telling them "shortly".
            expose_headers=["X-Trace-Id", "Retry-After"],
        )

    # **Added last of all, so it is outside even CORS.** Every layer below
    # writes responses of its own, a preflight answered by CORS, a 413 refused
    # unread, a 500 from the error handler, and those are exactly the
    # responses a per-route implementation would miss.
    #
    # The docs are the one place a `default-src 'none'` CSP is wrong, because
    # Swagger UI loads from a CDN. The exception is passed in only when the
    # docs exist, so prod does not carry a path exemption for a page it
    # refuses to serve.
    app.add_middleware(
        SecurityHeadersMiddleware,
        hsts=settings.hsts_enabled,
        unpoliced_paths=frozenset({"/docs", "/openapi.json"})
        if settings.docs_enabled
        else frozenset(),
    )
    return app
