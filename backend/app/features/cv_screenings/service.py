"""The rules about screening decisions, with no idea that HTTP exists.

Only one of them so far, and it is the one the table's shape forces on every
reader: **the latest screening wins.** Rows are append-only, so a re-run leaves
the previous decision in place, and code that forgets this shows the HR an
answer that was superseded. It is written once, here, rather than in each of
T14.2, T19 and T20 — which is also what stops `applications` from querying this
table itself.
"""

from collections.abc import Sequence
from uuid import UUID

from app.core.ownership import Scope
from app.features.cv_screenings import repository


async def decisions_of(scope: Scope, application_ids: Sequence[UUID]) -> dict[UUID, str]:
    """What each of these applications was last decided to be.

    An application that has not been screened is **absent from the result**
    rather than mapped to a value meaning "none": a caller that has to invent
    that value is a caller that can get it wrong, and "not screened yet" is
    already what a missing key says.

    An empty list of ids answers `{}` without a query — a page of no
    applications is a real page, and asking the database `IN ()` to find that
    out is a round trip for an answer already in hand.
    """
    if not application_ids:
        return {}

    newest = await repository.newest_for(scope, application_ids)
    return {screening.application_id: screening.decision for screening in newest}
