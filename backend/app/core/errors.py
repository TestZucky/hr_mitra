from typing import ClassVar, TypedDict


class FieldError(TypedDict):
    field: str
    message: str


class AppError(Exception):
    """An expected failure that maps to an HTTP error response. Raise a subclass.

    `detail` and `errors` are sent to the client: write them for the user and keep
    internals and other people's data out of them. `code` is the machine-readable
    contract clients branch on — pass a specific one (`"JOB_CLOSED"`) when the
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


class ConflictError(AppError):
    status = 409
    default_code = "CONFLICT"
    title = "Conflict"


class UnprocessableError(AppError):
    """The request is well-formed but breaks a business rule."""

    status = 422
    default_code = "VALIDATION_ERROR"
    title = "Request validation failed"
