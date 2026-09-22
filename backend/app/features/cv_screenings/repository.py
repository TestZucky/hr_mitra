"""Every query and write against `cv_screenings`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a list of applications cannot be made to report another HR's
decisions by passing the wrong ids.
"""

from collections.abc import Sequence
from uuid import UUID

from app.core.ownership import Scope
from app.features.cv_screenings.model import CvScreening


async def newest_for(scope: Scope, application_ids: Sequence[UUID]) -> Sequence[CvScreening]:
    """The most recent screening of each of these applications, of the caller's.

    One row per application at most, and none for an application nothing has
    screened yet — which is every application until T17 registers the task that
    writes these.
    """
    return await scope.newest_per(
        CvScreening,
        CvScreening.application_id.in_(application_ids),
        group=CvScreening.application_id,
        newest=CvScreening.created_at,
    )
