from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, uuid7


class HrUser(TimestampMixin, Base):
    """An HR who registered on their own. The customer, and the tenant (D10).

    There is no company account and no role: whoever owns a row may do
    everything to it, so `hr_user_id` on an owned table is the whole permission
    model. Personal data, `name` and `email` are the customer's own.
    """

    __tablename__ = "hr_users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)

    name: Mapped[str]
    # CITEXT compares case-insensitively, so the unique index rejects
    # `Sam@x.com` once `sam@x.com` exists and a login need not normalise first.
    email: Mapped[str] = mapped_column(CITEXT, unique=True)

    # Typed in at onboarding, which happens after registration, so the account
    # exists without it.
    company_name: Mapped[str | None]

    # Null for an HR who has only ever signed in through an identity provider.
    # Nullable from day one so adding Google SSO (D4) changes no column.
    password_hash: Mapped[str | None]

    # Signup is open, so an address is a claim until it is verified (T06).
    email_verified_at: Mapped[datetime | None]

    # Set by the lockout in T06.3, and **no longer written or read**: a lock on
    # the whole account let anybody keep its HR out, so the lock is now per
    # account and address, in Redis (`auth/lockout.py`). Kept until a release
    # that nothing running still reads it from can drop it.
    locked_until: Mapped[datetime | None]

    # What the free plan has been used for (D10). **Counters that only go up**:
    # the allowance was once counted from the rows, and erasing a candidate
    # deletes theirs, so upload, erase and upload again was a free plan
    # without end. Claimed through `hr_users.service.claim`, never set.
    cvs_used: Mapped[int] = mapped_column(server_default=text("0"))
    jobs_used: Mapped[int] = mapped_column(server_default=text("0"))
    ai_calls_used: Mapped[int] = mapped_column(server_default=text("0"))
