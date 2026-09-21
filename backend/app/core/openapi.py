"""What the published schema says an error looks like.

FastAPI documents a 422 as its own `HTTPValidationError` over
`application/json`, and says nothing at all about the other ways an endpoint
can refuse. Neither is what this API does: every error is RFC 9457 problem
details over `application/problem+json`, built in one place by
`app/core/error_handlers.py`.

A schema that describes a body the server never sends is worse than no schema,
because a client generated from it compiles and then breaks on the first 401.
"""

from collections.abc import Callable
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from pydantic import BaseModel, ConfigDict, Field

PROBLEM_MEDIA_TYPE = "application/problem+json"


class ProblemFieldError(BaseModel):
    """One rejected field. `field` is the path a client can highlight."""

    field: str
    message: str


class Problem(BaseModel):
    """The one error shape, exactly as `problem_response()` builds it.

    Keys whose value would be null are left out of the body rather than sent as
    `null`, so everything optional here is genuinely absent sometimes.
    """

    model_config = ConfigDict(populate_by_name=True)

    type: str = "about:blank"
    title: str
    status: int
    instance: str
    code: str
    detail: str | None = None
    errors: list[ProblemFieldError] | None = None
    trace_id: str | None = Field(default=None, alias="traceId")


def problems(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """The `responses=` entry documenting each status as a problem document.

    Passing 422 replaces FastAPI's own entry rather than adding to it, which is
    the point: that one is wrong by default on every endpoint that validates
    anything.
    """
    return {
        status: {
            "model": Problem,
            "description": HTTPStatus(status).phrase,
            "content": {PROBLEM_MEDIA_TYPE: {}},
        }
        for status in statuses
    }


def describe_problems_correctly(app: FastAPI) -> Callable[[], dict[str, Any]]:
    """Move each problem response's schema onto the media type it is sent as.

    `responses=` takes a `model`, which is what registers the schema in the
    document's components — but FastAPI files it under `application/json`
    whatever media type is asked for. The document that comes out of the box
    therefore promises the right shape on the wrong content type, which a
    generated client will believe.

    Rewriting it afterwards is the smallest fix that keeps `model` doing the
    registration. Install it with `app.openapi = describe_problems_correctly(app)`.
    """

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema

        schema = get_openapi(
            title=app.title, version=app.version, routes=app.routes, description=app.description
        )
        for path in schema.get("paths", {}).values():
            for operation in path.values():
                for response in operation.get("responses", {}).values():
                    content = response.get("content", {})
                    if PROBLEM_MEDIA_TYPE in content and "application/json" in content:
                        content[PROBLEM_MEDIA_TYPE] = content.pop("application/json")

        app.openapi_schema = schema
        return schema

    return openapi
