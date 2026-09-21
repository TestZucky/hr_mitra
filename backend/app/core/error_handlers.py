import logging
from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import AppError, FieldError
from app.core.logs import trace_id_var

logger = logging.getLogger(__name__)


def problem_response(
    *,
    status: int,
    code: str,
    title: str,
    instance: str,
    detail: str | None = None,
    errors: list[FieldError] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """The API's single error shape: RFC 9457 problem details plus `code`, `errors`, `traceId`."""
    body = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
        "instance": instance,
        "code": code,
        "errors": errors,
        "traceId": trace_id_var.get(),
    }
    return JSONResponse(
        {key: value for key, value in body.items() if value is not None},
        status_code=status,
        headers=headers,
        media_type="application/problem+json",
    )


# What pydantic puts in front of a message raised by a custom validator:
# "Value error, must be at least the minimum salary". The first half names the
# kind of error for a developer; the second half is the sentence a form shows
# next to the field, and it is the whole message the client should get.
_VALIDATOR_PREFIXES = ("Value error, ", "Assertion error, ")


def field_message(message: str) -> str:
    """The part of a validation message written for the person filling the form."""
    for prefix in _VALIDATOR_PREFIXES:
        if message.startswith(prefix):
            return message.removeprefix(prefix)
    return message


def _rejected(status: int, code: str) -> None:
    # Expected client mistakes are not errors; the access line carries the rest.
    logger.info(
        "request rejected", extra={"event": "http.rejected", "status": status, "code": code}
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError) -> JSONResponse:
        _rejected(exc.status, exc.code)
        return problem_response(
            status=exc.status,
            code=exc.code,
            title=exc.title,
            detail=exc.detail,
            errors=exc.errors,
            headers=exc.headers,
            instance=request.url.path,
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        _rejected(422, "VALIDATION_ERROR")
        # Only the location and message: pydantic's `input` would echo what the client sent.
        errors: list[FieldError] = [
            {
                "field": ".".join(str(part) for part in error["loc"][1:]) or str(error["loc"][0]),
                "message": field_message(error["msg"]),
            }
            for error in exc.errors()
        ]
        return problem_response(
            status=422,
            code="VALIDATION_ERROR",
            title="Request validation failed",
            errors=errors,
            instance=request.url.path,
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        # Raised by the framework: unknown route, wrong method, malformed request.
        status = HTTPStatus(exc.status_code)
        _rejected(status, status.name)
        return problem_response(
            status=status,
            code=status.name,
            title=status.phrase,
            detail=exc.detail if exc.detail != status.phrase else None,
            headers=exc.headers,
            instance=request.url.path,
        )


class UnhandledErrorMiddleware:
    """Turns any error nothing else handled into a generic 500 and logs it once, with its stack.

    It sits inside RequestLoggingMiddleware, so the log line and the response both
    carry the trace ID. The client is told nothing about the cause.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            logger.exception("unhandled error", extra={"event": "http.unhandled_error"})
            if response_started:
                raise  # too late for an error response; let the server drop the connection
            response = problem_response(
                status=500,
                code="INTERNAL_ERROR",
                title="Internal Server Error",
                detail="An unexpected error occurred. Quote the traceId when reporting it.",
                instance=scope["path"],
            )
            await response(scope, receive, send)
