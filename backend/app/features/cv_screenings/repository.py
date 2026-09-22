"""Every query and write against `cv_screenings`. The ORM does not leave this file.

Nothing here takes an `hr_user_id`: the owner comes from the `Scope` and is
applied by it, so a list of applications cannot be made to report another HR's
decisions by passing the wrong ids.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from app.core.ownership import Scope
from app.features.cv_screenings.model import CvScreening, ScreeningDecision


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


async def insert(
    scope: Scope,
    *,
    application_id: UUID,
    decision: ScreeningDecision,
    reason: str,
    matched_requirements: list[dict[str, Any]] | None = None,
    missing_requirements: list[dict[str, Any]] | None = None,
    uncertain_requirements: list[dict[str, Any]] | None = None,
    model_name: str | None = None,
    prompt_version: str | None = None,
) -> CvScreening:
    """One decision about one CV. **Never an update** — the table is
    append-only, and a re-run leaves the previous row where it is.

    The three lists default to empty rather than null, so "nothing was missing"
    and "nobody looked" are not the same value to read back. `model_name` and
    `prompt_version` stay null when no model was called: the rules in code
    settled it (T17.1), or nothing could be read at all (T15.2), and naming a
    model there would claim something that never ran.
    """
    return await scope.insert(
        CvScreening(
            application_id=application_id,
            decision=decision,
            reason=reason,
            matched_requirements=matched_requirements or [],
            missing_requirements=missing_requirements or [],
            uncertain_requirements=uncertain_requirements or [],
            model_name=model_name,
            prompt_version=prompt_version,
        )
    )
