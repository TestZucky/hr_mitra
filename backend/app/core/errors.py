from typing import ClassVar, TypedDict


class FieldError(TypedDict):
    field: str
    message: str


class AppError(Exception):
    """An expected failure that maps to an HTTP error response. Raise a subclass.

    `detail` and `errors` are sent to the client: write them for the user and keep
    internals and other people's data out of them. `code` is the machine-readable
    contract clients branch on, pass a specific one (`"JOB_CLOSED"`) when the
    default for the type is too coarse, and never reword one that is in use.
    """

    status: ClassVar[int]
    default_code: ClassVar[str]
    title: ClassVar[str]

    def __init__(
        self, detail: str, *, code: str | None = None, errors: list[FieldError] | None = None
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.code = code or self.default_code
        self.errors = errors
        # Response headers this failure needs, for the few that mean nothing
        # without one, `Retry-After` on a 429. Set by the subclass.
        self.headers: dict[str, str] | None = None


class UnauthenticatedError(AppError):
    status = 401
    default_code = "UNAUTHENTICATED"
    title = "Authentication required"


class ForbiddenError(AppError):
    status = 403
    default_code = "FORBIDDEN"
    title = "Not allowed"


class NotFoundError(AppError):
    status = 404
    default_code = "NOT_FOUND"
    title = "Not found"


class ServiceUnavailableError(AppError):
    """A dependency this request needs is not answering. Not a bug, a 500
    would say the code is broken and fill the logs with stack traces for what
    is an operational condition.
    """

    status = 503
    default_code = "SERVICE_UNAVAILABLE"
    title = "Temporarily unavailable"


class ConflictError(AppError):
    status = 409
    default_code = "CONFLICT"
    title = "Conflict"


class TooManyRequestsError(AppError):
    """The caller is being throttled. `retry_after` becomes the header of that
    name, which is what tells a client to wait rather than hammer harder."""

    status = 429
    default_code = "TOO_MANY_REQUESTS"
    title = "Too many requests"

    def __init__(self, detail: str, *, retry_after: int, code: str | None = None) -> None:
        super().__init__(detail, code=code)
        self.headers = {"Retry-After": str(retry_after)}


class UnprocessableError(AppError):
    """The request is well-formed but breaks a business rule."""

    status = 422
    default_code = "VALIDATION_ERROR"
    title = "Request validation failed"
