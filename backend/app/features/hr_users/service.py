"""What other features are allowed to ask about an HR.

Thin on purpose: `hr_users` owns the account, and the rules about signing in
belong to `auth`. What this adds is the boundary, `auth` gets the two fields a
login needs, not the ORM row, so a column here is not a thing another feature
can come to depend on.
"""

from collections.abc import Collection
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, NamedTuple
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.countries import COUNTRIES, INDIA
from app.features.hr_users import repository
from app.features.hr_users.model import HrUser


class Credentials(NamedTuple):
    """What it takes to check a password, and nothing else.

    `password_hash` is `None` for an HR who has only ever signed in through an
    identity provider (D4). That is not a login failure to report differently,
    it is simply a password that will never match.

    `email_verified` comes along because the caller needs it in the same
    breath; fetching it separately would be a second query for a column
    already read.
    """

    hr_user_id: UUID
    password_hash: str | None
    # Signing in is refused until the address is confirmed (D4), so this is
    # part of what it takes to decide a login rather than something looked up
    # afterwards.
    email_verified: bool


async def credentials_for(db: AsyncSession, email: str) -> Credentials | None:
    """`None` when nobody has that address. The caller must not let that show:
    see `auth.service.sign_in`, which does the same work either way.
    """
    hr_user = await repository.get_by_email(db, email)
    if hr_user is None:
        return None
    return Credentials(
        hr_user.id,
        hr_user.password_hash,
        hr_user.email_verified_at is not None,
    )


class Profile(NamedTuple):
    """What an HR may be told about themselves. Not the row: `password_hash`
    and `locked_until` are ours, and would be published by any DTO built from
    the model rather than from this.
    """

    name: str
    email: str
    company_name: str | None
    # Not the timestamp: when it happened is ours, and a client only ever asks
    # whether it has.
    email_verified: bool
    # Where they are, as an ISO 3166 code (`hr_users.model`).
    country: str


def _profile_of(hr_user: HrUser) -> Profile:
    """The one place the row becomes the four fields a client may see, so a
    column added to `hr_users` cannot reach a response through either reader."""
    return Profile(
        hr_user.name,
        hr_user.email,
        hr_user.company_name,
        hr_user.email_verified_at is not None,
        hr_user.country,
    )


async def profile_for(db: AsyncSession, hr_user_id: UUID) -> Profile | None:
    """`None` when the account has gone. Sessions cascade with it, so a caller
    in this state should not exist, but a deleted account must read as signed
    out rather than as a crash.
    """
    hr_user = await repository.get_by_id(db, hr_user_id)
    return None if hr_user is None else _profile_of(hr_user)


async def update_profile(
    db: AsyncSession, hr_user_id: UUID, changes: dict[str, Any]
) -> Profile | None:
    """Change what an HR says about themselves, and hand back the result.

    Only the two fields `repository.EDITABLE` names. **The address is not one
    of them**: it is the login, and changing it would have to prove the new one
    belongs to whoever typed it before anything moved, a verification flow, not
    a text field on this form.

    `changes` holds only what was sent, so an absent key means "leave it" and an
    explicit `None` on `company_name` means "I do not have one". `None` here
    means the account has gone, exactly as `profile_for` does.
    """
    hr_user = await repository.apply_profile_changes(db, hr_user_id, changes)
    return None if hr_user is None else _profile_of(hr_user)


async def create(
    db: AsyncSession,
    *,
    name: str,
    email: str,
    password_hash: str,
    company_name: str | None = None,
    country: str = INDIA,
) -> UUID | None:
    """Register an HR, or `None` when the address is already taken.

    `None` rather than an exception, because the caller does not treat a taken
    address as a failure, it must answer exactly as it would have anyway.

    The unique index decides, not a look-then-insert: two signups for the same
    address at the same moment would both find it free. A savepoint keeps the
    conflict from poisoning the caller's transaction.
    """
    try:
        async with db.begin_nested():
            hr_user = await repository.insert(
                db,
                name=name,
                email=email,
                company_name=company_name,
                password_hash=password_hash,
                country=country,
            )
    except IntegrityError:
        return None
    return hr_user.id


async def set_password(db: AsyncSession, hr_user_id: UUID, password_hash: str) -> None:
    """Replace the account's password, and lift any lock on it. Only ever
    called once the caller has proven they read the account's email."""
    await repository.set_password_hash(db, hr_user_id, password_hash)


async def mark_verified(db: AsyncSession, hr_user_id: UUID) -> None:
    """Record that the address has been confirmed. Idempotent.

    The first confirmation is the one kept: a second link clicked a week later
    should not rewrite when the address was actually proven.
    """
    await repository.set_email_verified_at(db, hr_user_id, datetime.now(UTC))


async def has_verified_email(db: AsyncSession, hr_user_id: UUID) -> bool:
    """Whether the address has been confirmed.

    Signing up is open, so an address is a claim until somebody proves they
    read a message sent to it (D4). What an unverified account may *do* is
    decided by the feature deciding it, not here.
    """
    hr_user = await repository.get_by_id(db, hr_user_id)
    return hr_user is not None and hr_user.email_verified_at is not None


def can_use_app(country: str) -> bool:
    """Whether an HR in `country` may use the app (2026-10-11). Anybody may
    sign up, from any country, so we see where interest comes from; only an
    HR in a country we offer (`core.countries.COUNTRIES`) gets further. The
    others see that we will reach out once it is."""
    return country in COUNTRIES


async def can_open_jobs(db: AsyncSession, hr_user_id: UUID) -> bool:
    """`can_use_app` for an account, checked where an opening is made: without
    one nothing else in the app can be done, so this is the one gate."""
    hr_user = await repository.get_by_id(db, hr_user_id)
    return hr_user is not None and can_use_app(hr_user.country)


class Signups(NamedTuple):
    """How many HRs the product has, for the owner (T41)."""

    total: int
    verified: int
    last_7_days: int
    last_30_days: int


async def signups(db: AsyncSession) -> Signups:
    """Counted across every account, the owner's question, never an HR's."""
    return Signups(*await repository.signup_counts(db))


async def signups_per_country(db: AsyncSession) -> dict[str, int]:
    """Accounts per country, every HR's, for the owner (2026-10-11)."""
    return await repository.country_counts(db)


class Account(NamedTuple):
    """One HR as the owner sees them (T41): who, since when, and whether the
    address is confirmed. Not the name or company, the address alone is what
    makes a row mean something, and it is all the owner needs."""

    hr_user_id: UUID
    email: str
    signed_up_at: datetime
    verified: bool
    country: str


async def accounts_page(
    db: AsyncSession, *, after: UUID | None, limit: int
) -> tuple[list[Account], UUID | None]:
    """A page of every HR, newest first, and the cursor for the next one.

    Asks for one row more than the page holds, only to learn whether there is
    another page without counting the table.
    """
    found = await repository.newest_page(db, after=after, limit=limit + 1)
    page = [
        Account(row.id, row.email, row.created_at, row.email_verified_at is not None, row.country)
        for row in found[:limit]
    ]
    return page, page[-1].hr_user_id if len(found) > limit else None


async def emails_of(db: AsyncSession, hr_user_ids: Collection[UUID]) -> dict[UUID, str]:
    """The address of each of these HRs, for the owner (T42); absent if gone."""
    return await repository.emails_of(db, hr_user_ids) if hr_user_ids else {}


class Usage(StrEnum):
    """What the free plan counts (D10), named as the column that holds it."""

    CVS = "cvs_used"
    JOBS = "jobs_used"
    AI_CALLS = "ai_calls_used"


async def claim(
    db: AsyncSession, hr_user_id: UUID, usage: Usage, amount: int, allowance: int
) -> bool:
    """Take `amount` of the free plan's `usage`, or nothing if that would go
    past `allowance`. **The only way these numbers move up**, and nothing
    moves them down but `release` of part of a claim that went unused, of
    a CV nothing could be read from, or of an interview link no call was
    ever started on: erasing, archiving or replacing something gives nothing
    back.

    Holds this HR's row locked until the transaction ends, so claims by one
    HR happen one after another, however many requests arrive at once. **Keep
    that transaction short**: every other claim by the same person waits on
    it, and a CV upload claims in a transaction of its own for that reason."""
    return await repository.claim_usage(db, hr_user_id, usage, amount, allowance)


async def release(db: AsyncSession, hr_user_id: UUID, usage: Usage, amount: int) -> None:
    """Hand back what a claim did not use, a CV of the batch that was refused,
    or a whole batch whose upload failed, a CV nothing could be read from, and
    an interview link no call was ever started on (decided 2026-09-29). Never
    for something that was used."""
    if amount > 0:
        await repository.release_usage(db, hr_user_id, usage, amount)


async def used(db: AsyncSession, hr_user_id: UUID, usage: Usage) -> int:
    return await repository.usage_of(db, hr_user_id, usage)
