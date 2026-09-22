"""The rules about screening decisions, with no idea that HTTP exists.

The one the table's shape forces on every reader: **the latest screening
wins.** Rows are append-only, so a re-run leaves the previous decision in
place, and code that forgets this shows the HR an answer that was superseded.
It is written once, here, rather than in each of T14.2, T19 and T20 — which is
also what stops `applications` from querying this table itself.

And the other direction: **a screening is recorded, never edited.** The write
below is the one seam for it, so `applications` does not reach into this
feature's rows and T17.3 has somewhere to put a real decision rather than
inventing a second path to the same table.
"""

import logging
from collections.abc import Sequence
from uuid import UUID

from app.core.ownership import Scope
from app.features.cv_screenings import repository
from app.features.cv_screenings.model import CvScreening, ScreeningDecision

logger = logging.getLogger(__name__)

# What this event is called in the log. Never reword one in use.
SCREENING_RECORDED = "screening.recorded"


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


async def record(
    scope: Scope,
    *,
    application_id: UUID,
    decision: ScreeningDecision,
    reason: str,
) -> CvScreening:
    """Write down what was decided about one CV.

    Only the parts every screening has. T17.3 widens this when it has matched,
    missing and uncertain requirements to put in one — the shape is on the
    repository already, and a caller that has none of them should not have to
    pass three empty lists to say so.

    The decision and the reason are logged; **the reason is not**, beyond its
    length. It is written about a named candidate from the text of their CV,
    and logs are not somewhere a candidate's file should end up.
    """
    screening = await repository.insert(
        scope, application_id=application_id, decision=decision, reason=reason
    )
    logger.info(
        "a CV was screened",
        extra={
            "event": SCREENING_RECORDED,
            "hrUserId": str(scope.hr_user_id),
            "applicationId": str(application_id),
            "decision": decision,
        },
    )
    return screening
