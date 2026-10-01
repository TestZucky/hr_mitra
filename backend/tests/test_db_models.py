import time
import uuid

import app.features  # noqa: F401  (puts every table on the metadata below)
from app.core.db import TIMESTAMP_BITS, Base, uuid7


def test_uuid7_is_a_valid_version_7_uuid() -> None:
    """Version and variant bits, the two things a hand-written generator gets wrong."""
    value = uuid7()

    assert value.version == 7
    assert value.variant == uuid.RFC_4122


def test_uuid7_carries_the_time_it_was_made() -> None:
    """The point of version 7: ids made later sort after ids made earlier, so
    inserts land at the end of the index instead of all through it."""
    before_ms = time.time_ns() // 1_000_000

    value = uuid7()

    after_ms = time.time_ns() // 1_000_000
    assert before_ms <= value.int >> (128 - TIMESTAMP_BITS) <= after_ms


def test_uuid7s_made_in_the_same_millisecond_are_still_unique() -> None:
    """These are primary keys, and a whole batch of them is written in one tick."""
    assert len({uuid7() for _ in range(10_000)}) == 10_000


# The only tables with no owner, each for a reason: `hr_users` is the owner,
# and `free_plan_usage` belongs to the person behind an address, on purpose
# outliving any one account (2026-09-28), and so does `plan_grants`, what that
# person bought, which is theirs for life (2026-10-02). A table added here
# needs as good a reason, since nothing can filter it by caller.
UNOWNED = {"hr_users", "free_plan_usage", "plan_grants"}


def test_every_table_but_hr_users_carries_the_tenant_key() -> None:
    """D10: `hr_user_id` is the whole permission model. A table that forgets it
    cannot be filtered by owner, so one HR's rows leak into another's list, and
    that is a schema mistake, made once and then lived with. Deliberately over
    the whole metadata rather than a list of models, so the next table added is
    covered by this test without anyone remembering to add it.
    """
    tables = {name: table for name, table in Base.metadata.tables.items() if name not in UNOWNED}

    assert tables, "the metadata is empty, no model module was imported"
    for name, table in tables.items():
        assert "hr_user_id" in table.columns, f"{name} has no owner"
