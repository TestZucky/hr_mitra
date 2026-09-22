"""The HTTP contract for the audit trail: what an HR reads of their own history."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.features.audit_logs.model import AuditLog
from app.features.audit_logs.service import Trail

# A page nobody asked to size. Fifty fills a screen of one-line entries — more
# than the twenty a list of openings gets, because these are short and read in
# runs. The ceiling is what stops `?limit=100000` from being a way to ask for
# somebody's whole history in one request.
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200

# Long enough for any action this product writes, short enough that the
# parameter is not itself a payload.
MAX_ACTION_LENGTH = 64


class AuditEntry(BaseModel):
    """One line of the trail.

    **`ipAddress` is here on purpose.** It is the HR's own address, on the HR's
    own record, and "was that me?" is most often answered by looking at where
    something was done from. It is also the only personal data in this table,
    and it is the reader's own.

    What is deliberately absent is anything about anybody *else*: no candidate
    names, no file names, no email addresses. The table holds ids and is built
    to outlive account and candidate deletion (T30), and this response cannot
    show what is not stored.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: int
    # `application.cv_downloaded`, `job.published`. The API's own vocabulary
    # rather than a sentence: a screen writes the sentence, and a reworded one
    # here would break every client that matched on it.
    action: str
    entity_type: str | None
    entity_id: UUID | None
    ip_address: str | None
    created_at: datetime

    @classmethod
    def of(cls, entry: AuditLog) -> "AuditEntry":
        return cls(
            id=entry.id,
            action=entry.action,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            # **Read back as an `IPv4Address`, not a `str`.** The column is
            # `INET`, and psycopg hands back the address object whatever the
            # model's annotation says — which nothing noticed until something
            # read this table. Converted here, at the boundary that decides the
            # shape, rather than by loosening the field to `Any`.
            ip_address=None if entry.ip_address is None else str(entry.ip_address),
            created_at=entry.created_at,
        )


class AuditPage(BaseModel):
    """One page of the trail, and how to ask for the next.

    `nextCursor` is null on the last page — the only thing a client needs to
    know to stop. No total: counting every entry an account has ever made, to
    render fifty, is work nobody reads.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    items: list[AuditEntry]
    next_cursor: int | None

    @classmethod
    def of(cls, trail: Trail) -> "AuditPage":
        return cls(
            items=[AuditEntry.of(entry) for entry in trail.entries],
            next_cursor=trail.next_cursor,
        )
