"""The HTTP contract for applications: what comes back from a bulk CV upload."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.features.applications.model import Application
from app.features.applications.service import Accepted, Rejected

# A page nobody asked to size. Twenty fills a screen and matches `GET /jobs`;
# the ceiling is what stops `?limit=100000` from being a way to ask the
# database for every CV at once. A hundred is also one bulk upload, so a screen
# that has just sent a batch can ask for it in one page.
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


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


class ApplicationSummary(BaseModel):
    """One CV as a row in a list.

    Built from the model by hand rather than from its columns, like every other
    response here: that is what keeps a column rename from becoming an API
    change, and what stops a column added later from publishing itself.

    **`cv_parsed_text` and `cv_parsed_data` are deliberately not here.** The
    whole CV as text is the largest thing on the row and this is the endpoint a
    screen polls every few seconds while a batch is being screened (T14.4) —
    sending a hundred CVs' worth of text on each poll is the shape that works
    until somebody uploads a real folder. The detail page (T19) is where the
    parsed data belongs. `cv_storage_uri` is absent for the same reason it is
    absent from a job: the bucket's layout is ours.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    # What the HR called the file, which is how they recognise a row before
    # anything has been parsed out of it.
    cv_file_name: str
    status: str
    # Why it is FAILED, written for the HR to read. Null at every other status.
    failure_reason: str | None

    # Filled by T16 from the CV itself, so null here means not parsed yet or not
    # found in the file. They are on the list rather than only on the detail
    # page because this *is* the candidate table (T14.4) — a row nobody can put
    # a name to is not one an HR can work with.
    candidate_name: str | None
    candidate_email: str | None
    candidate_phone_number: str | None

    # The latest screening's verdict — PASS, REJECT or REVIEW — or null when
    # nothing has screened this CV yet, which is every row until T17. The
    # evidence behind it is not here: a list shows the verdict, and what matched
    # or was missing is the detail page's (T19) and T14.5's.
    decision: str | None

    @classmethod
    def of(cls, application: Application, decision: str | None) -> "ApplicationSummary":
        return cls(
            id=application.id,
            cv_file_name=application.cv_file_name,
            status=application.status,
            failure_reason=application.failure_reason,
            candidate_name=application.candidate_name,
            candidate_email=application.candidate_email,
            candidate_phone_number=application.candidate_phone_number,
            decision=decision,
        )


class ApplicationPage(BaseModel):
    """One page of applications, and how to ask for the next.

    `nextCursor` is null on the last page, which is the only thing a client
    needs to know to stop — no total, because counting every CV of every
    opening to render twenty is work nobody reads.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    items: list[ApplicationSummary]
    next_cursor: UUID | None
