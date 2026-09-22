"""The HTTP contract for applications: what comes back from a bulk CV upload."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.features.applications.service import Accepted, Rejected


class AcceptedCv(BaseModel):
    """One file that became an application.

    `status` travels with the id because it is what the HR is shown next to the
    file, and because it is the field that then changes on its own: UPLOADED
    here, PROCESSING while the worker has it, SCREENED or FAILED afterwards
    (T14.2 is what a client reads those from).
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    # Where the file was in the request. What a client matches the answer back
    # to the file it picked — two files dragged from two folders can share a
    # name, and then the name identifies neither.
    index: int
    file_name: str
    application_id: UUID
    status: str

    @classmethod
    def of(cls, accepted: Accepted) -> "AcceptedCv":
        return cls(
            index=accepted.index,
            file_name=accepted.application.cv_file_name,
            application_id=accepted.application.id,
            status=accepted.application.status,
        )


class RejectedCv(BaseModel):
    """One file that was not taken, and why.

    `code` is what a client branches on and `message` is what it shows. Both,
    rather than one of them: the same refusal has to be actionable to a person
    and machine-readable to the screen that groups them.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    index: int
    file_name: str
    code: str
    message: str

    @classmethod
    def of(cls, rejected: Rejected) -> "RejectedCv":
        return cls(
            index=rejected.index,
            file_name=rejected.file_name,
            code=rejected.code,
            message=rejected.message,
        )


class UploadResult(BaseModel):
    """What became of every file in the batch.

    Two lists rather than one with a flag on each entry: the screen that shows
    this has two jobs — start watching what is being screened, and tell the HR
    what to send again — and they read different fields.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    accepted: list[AcceptedCv]
    rejected: list[RejectedCv]

    @classmethod
    def of(cls, accepted: list[Accepted], rejected: list[Rejected]) -> "UploadResult":
        return cls(
            accepted=[AcceptedCv.of(item) for item in accepted],
            rejected=[RejectedCv.of(item) for item in rejected],
        )
