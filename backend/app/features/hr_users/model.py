from datetime import datetime
from uuid import UUID

from sqlalchemy import String, text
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

    # Where the HR is (2026-10-03), as an ISO 3166 code. India for every
    # account made before signup asked (2026-10-11); since then any country
    # in `core.world.WORLD`, and only one in `core.countries.COUNTRIES` may
    # use the app. The AI phone screen's voice followed it until 2026-10-07,
    # and follows the opening's country now (`jobs.country`); kept for
    # payments.
    country: Mapped[str] = mapped_column(String(2), server_default=text("'IN'"))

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

    # Whose free plan this account spends: the address in one form, hashed
    # (`email_key.py`). Not unique, on purpose: two addresses for one inbox
    # are two accounts on one plan.
    email_key: Mapped[str] = mapped_column(String(64), index=True)

    # No longer read or written: usage moved to `FreePlanUsage`, which a
    # deleted account does not take with it. Kept until a release that nothing
    # running still writes them from can drop them.
    cvs_used: Mapped[int] = mapped_column(server_default=text("0"))
    jobs_used: Mapped[int] = mapped_column(server_default=text("0"))
    ai_calls_used: Mapped[int] = mapped_column(server_default=text("0"))


class FreePlanUsage(TimestampMixin, Base):
    """What one person has used of the free plan (D10), by `email_key`.

    **Counters that only go up**, and **not owned by an account**: erasing a
    candidate, deleting the account and signing up again, or a second address
    for the same inbox all land on this row, with the numbers already on it.
    Claimed through `hr_users.service.claim`, never set. Holds no address,
    only its hash.
    """

    __tablename__ = "free_plan_usage"

    email_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    cvs_used: Mapped[int] = mapped_column(server_default=text("0"))
    jobs_used: Mapped[int] = mapped_column(server_default=text("0"))
    ai_calls_used: Mapped[int] = mapped_column(server_default=text("0"))
