"""Building blocks shared by every model: the primary-key generator and timestamps."""

import secrets
import time
from datetime import datetime
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

UUID_VERSION_7 = 0x7
RFC_9562_VARIANT = 0b10
TIMESTAMP_BITS = 48
RANDOM_BITS = 74  # 12 bits of rand_a plus 62 of rand_b


def uuid7() -> UUID:
    """A time-ordered UUID, as specified by RFC 9562 §5.7.

    Primary keys are UUIDs so an id can be generated before the row is written
    and reveals nothing about how many rows exist. Version 7 rather than 4
    because the first 48 bits are the millisecond the id was made: new rows land
    at the right-hand edge of the primary-key index instead of scattering random
    values through it, which is what makes a UUID key expensive.

    Hand-written because `uuid.uuid7` is Python 3.14 and this runs on 3.13.
    Within one millisecond the order is random, not sequential — the RFC's
    optional monotonic counter buys nothing here, where ordering matters for
    index locality and never for correctness.
    """
    timestamp_ms = time.time_ns() // 1_000_000
    random_bits = secrets.randbits(RANDOM_BITS)
    value = (
        (timestamp_ms & (2**TIMESTAMP_BITS - 1)) << 80
        | UUID_VERSION_7 << 76
        | (random_bits >> 62) << 64
        | RFC_9562_VARIANT << 62
        | random_bits & (2**62 - 1)
    )
    return UUID(int=value)


class TimestampMixin:
    """`created_at` and `updated_at`, written by the database rather than the app.

    `now()` is the transaction's start time, so every row written by one request
    carries the same timestamp, and a clock-skewed instance cannot date a row in
    the future. `onupdate` is applied by SQLAlchemy on any UPDATE it emits — a
    hand-written UPDATE has to set the column itself.
    """

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
