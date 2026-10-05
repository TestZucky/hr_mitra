"""Every state-changing action is in the trail (T20a.1).

The log is the HR's own record, and it is what a security question after the
fact gets answered from, "did I move that candidate on, or did somebody with
my password?". A record with holes in it answers that question wrongly rather
than not at all, which is worse.

Two tests carry the weight, and they fail for different reasons. One is
**structural**: every endpoint that changes something is named here, as audited
or as deliberately exempt, so an endpoint added later cannot quietly arrive
without anybody deciding. The other is **behavioural**: one HR's whole working
day, from signing up to deciding about a candidate, leaves the trail it should.
"""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.service import (
    CANDIDATE_ERASED,
    CV_DOWNLOADED,
    CV_UPLOADED,
    QUESTIONS_WRITTEN,
    REJECTED_BY_HR,
    SCREENING_RETRIED,
    SHORTLISTED,
)
from app.features.audit_logs.model import AuditLog
from app.features.auth.resource import SESSION_COOKIE
from app.features.auth.service import (
    PASSWORD_CHANGED,
    PASSWORD_RESET,
    PASSWORD_RESET_REQUESTED,
    PROFILE_UPDATED,
    SIGNED_IN,
    SIGNED_OUT,
    SIGNUP_DUPLICATE,
    VERIFICATION_RESENT,
    VERIFIED,
)
from app.features.hr_users.model import HrUser
from app.features.interviews.service import COMPLETED as INTERVIEW_COMPLETED
from app.features.interviews.service import PHOTO_TAKEN as INTERVIEW_PHOTO_TAKEN
from app.features.interviews.service import RECORDING_PLAYED as INTERVIEW_RECORDING_PLAYED
from app.features.interviews.service import RESENT as INTERVIEW_RESENT
from app.features.interviews.service import STARTED as INTERVIEW_STARTED
from app.features.jobs.service import (
    JD_DOWNLOADED,
    JD_UPLOADED,
    JOB_ARCHIVED,
    JOB_CLOSED,
    JOB_CREATED,
    JOB_PAUSED,
    JOB_PUBLISHED,
    JOB_RESTORED,
    JOB_RESUMED,
    JOB_REVIEWED,
    JOB_UPDATED,
    REQUIREMENTS_CORRECTED,
)
from app.main import create_app
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"


A_JOB: dict[str, Any] = {
    "title": "Senior Backend Engineer",
    "description": "Python and PostgreSQL, five years or more.",
    "department": "Engineering",
    "location": "Pune",
    "workMode": "HYBRID",
    "salaryPeriod": "YEAR",
    "salaryMin": 1800000,
    "salaryMax": 2400000,
}

# Every endpoint that changes something, and the action it writes. The point of
# spelling out the path is that a new one has to be added here on purpose.
AUDITED: dict[tuple[str, str], str] = {
    # Nothing to record for an address nobody has: there is no account until
    # the code comes back. A taken address is recorded against its owner.
    ("POST", "/auth/register"): SIGNUP_DUPLICATE,
    # The confirmation is what makes the account (D4, revised 2026-09-27), and
    # records `auth.signed_up` before this.
    ("POST", "/auth/verify"): VERIFIED,
    ("POST", "/auth/resend-verification"): VERIFICATION_RESENT,
    ("POST", "/auth/login"): SIGNED_IN,
    # An owner's second half (D22): the code is what opens the session.
    ("POST", "/auth/login/code"): SIGNED_IN,
    ("POST", "/auth/logout"): SIGNED_OUT,
    ("PATCH", "/auth/me"): PROFILE_UPDATED,
    ("POST", "/auth/password"): PASSWORD_CHANGED,
    ("POST", "/auth/password-reset"): PASSWORD_RESET_REQUESTED,
    ("POST", "/auth/password-reset/confirm"): PASSWORD_RESET,
    ("POST", "/jobs"): JOB_CREATED,
    ("POST", "/jobs/drafts"): JOB_CREATED,
    ("POST", "/jobs/{job_id}/review"): JOB_REVIEWED,
    ("PATCH", "/jobs/{job_id}"): JOB_UPDATED,
    ("POST", "/jobs/{job_id}/archive"): JOB_ARCHIVED,
    ("POST", "/jobs/{job_id}/restore"): JOB_RESTORED,
    ("PUT", "/jobs/{job_id}/jd"): JD_UPLOADED,
    ("PUT", "/jobs/{job_id}/requirements"): REQUIREMENTS_CORRECTED,
    ("POST", "/jobs/{job_id}/applications"): CV_UPLOADED,
    ("POST", "/applications"): CV_UPLOADED,
    ("POST", "/applications/{application_id}/screening/retry"): SCREENING_RETRIED,
    ("PUT", "/applications/{application_id}/decision"): SHORTLISTED,
    ("POST", "/applications/{application_id}/prescreen-questions"): QUESTIONS_WRITTEN,
    ("POST", "/candidates/erasure"): CANDIDATE_ERASED,
    ("DELETE", "/applications/{application_id}"): CANDIDATE_ERASED,
    # The interview (D21): the HR sending a new link, and the candidate's own
    # two steps, recorded against the HR who owns the interview.
    ("POST", "/applications/{application_id}/interview"): INTERVIEW_RESENT,
    ("POST", "/interviews/{token}/start"): INTERVIEW_STARTED,
    ("POST", "/interviews/{token}/recording"): INTERVIEW_COMPLETED,
    ("POST", "/interviews/{token}/photo"): INTERVIEW_PHOTO_TAKEN,
}

# An entry here needs a reason a reviewer would accept, "it changes nothing a
# person could be asked about later", and not "we forgot".
EXEMPT: dict[tuple[str, str], str] = {
    # Telling us something changes none of the HR's openings, candidates or
    # account, and the `feedback` row it writes is its own record.
    ("POST", "/feedback/reports"): "a message to us, kept in `feedback`",
    ("POST", "/feedback/ratings"): "a rating, kept in `feedback`",
    ("POST", "/feedback/contact"): "a message to us, from anybody, kept in `feedback`",
    # The call for an attempt `start` already recorded, once per start; the
    # call and what the server heard of it are kept on the interview row.
    ("POST", "/interviews/{token}/call"): "the call for an audited start, kept on the interview",
    # Which overview card a candidate counts on: no candidate is moved, and a
    # card left out of a dashboard is not something anybody is asked about.
    ("POST", "/applications/attention/{pile}/done"): "hides a card on the overview, moves nobody",
}

# Reads that are recorded anyway, because the thing read is a file of somebody's
# personal data and who opened it is the question an erasure request asks
# (D9, T30). They are not in the sweep above, which is about what *changes*.
AUDITED_READS = {
    ("GET", "/jobs/{job_id}/jd"): JD_DOWNLOADED,
    ("GET", "/applications/{application_id}/cv"): CV_DOWNLOADED,
    # Somebody's voice (D21).
    ("GET", "/applications/{application_id}/interview/recording"): INTERVIEW_RECORDING_PLAYED,
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def _mutating_endpoints() -> set[tuple[str, str]]:
    """Every POST, PUT, PATCH and DELETE the application serves, read from its
    own schema rather than from a list somebody keeps up to date."""
    spec = create_app().openapi()
    return {
        (method.upper(), path)
        for path, operations in spec["paths"].items()
        for method in operations
        if method.upper() in {"POST", "PUT", "PATCH", "DELETE"}
    }


def test_every_state_changing_endpoint_is_accounted_for() -> None:
    """**The test that catches the next one.** An endpoint that changes
    something and is not in either table above is one nobody decided about,
    which is how a trail develops a hole that is only noticed when it is
    needed."""
    unaccounted = _mutating_endpoints() - set(AUDITED) - set(EXEMPT)

    assert unaccounted == set(), (
        f"these endpoints change something and are in neither table: {sorted(unaccounted)}"
    )


def test_the_tables_do_not_name_endpoints_that_are_gone() -> None:
    """The other direction: a path renamed or removed leaves an entry that
    reads as coverage of something that no longer exists."""
    served = _mutating_endpoints() | set(AUDITED_READS)
    named = set(AUDITED) | set(EXEMPT) | set(AUDITED_READS)

    assert named - served == set()


async def _trail(db: AsyncSession) -> Sequence[AuditLog]:
    db.expire_all()  # written by another connection since this one last looked
    return (await db.scalars(select(AuditLog).order_by(AuditLog.id))).all()


async def _verified_hr(client: AsyncClient, db: AsyncSession) -> None:
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


def test_a_days_work_leaves_the_trail_it_should() -> None:
    """One HR, one opening, one candidate, end to end. Each of these is a thing
    somebody could later be asked whether they did."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(client, db)

            created = await client.post("/jobs", json=A_JOB)
            assert created.status_code == HTTPStatus.CREATED
            job_id = created.json()["id"]

            assert (
                await client.patch(f"/jobs/{job_id}", json={"department": "Platform"})
            ).status_code == HTTPStatus.OK
            assert (
                await client.put(
                    f"/jobs/{job_id}/jd",
                    files={"file": ("jd.pdf", b"%PDF-1.7\nrole\n%%EOF", PDF_TYPE)},
                )
            ).status_code == HTTPStatus.OK
            assert (await client.get(f"/jobs/{job_id}/jd")).status_code == HTTPStatus.OK
            assert (
                await client.put(
                    f"/jobs/{job_id}/requirements",
                    json={
                        "requirements": [
                            {
                                "kind": "SKILL",
                                "label": "Python",
                                "necessity": "REQUIRED",
                                "alternatives": [],
                                "minimumYears": None,
                            }
                        ]
                    },
                )
            ).status_code == HTTPStatus.OK

            # Reviewed, then published: a draft takes no CVs (T36).
            assert (
                await client.patch(f"/jobs/{job_id}", json={"status": "OPEN"})
            ).status_code == HTTPStatus.OK

            uploaded = await client.post(
                f"/jobs/{job_id}/applications",
                files=[("files", ("priya.pdf", b"%PDF-1.7\ncv\n%%EOF", PDF_TYPE))],
            )
            assert uploaded.status_code == HTTPStatus.ACCEPTED
            application_id = uploaded.json()["accepted"][0]["applicationId"]
            # What the worker leaves behind: a decision waits for the screening.
            stored = await db.get(Application, UUID(application_id))
            assert stored is not None
            stored.status = ApplicationStatus.SCREENED
            await db.commit()

            detail = await client.get(f"/applications/{application_id}")
            assert detail.status_code == HTTPStatus.OK
            assert (
                await client.get(f"/applications/{application_id}/cv")
            ).status_code == HTTPStatus.OK
            assert (
                await client.put(
                    f"/applications/{application_id}/decision",
                    json={
                        "decision": "REJECTED",
                        "expectedUpdatedAt": detail.json()["updatedAt"],
                    },
                )
            ).status_code == HTTPStatus.OK
            assert (await client.post("/auth/logout")).status_code == HTTPStatus.NO_CONTENT

            actions = [entry.action for entry in await _trail(db)]

            assert actions == [
                SIGNED_IN,
                JOB_CREATED,
                JOB_UPDATED,
                JD_UPLOADED,
                JD_DOWNLOADED,
                REQUIREMENTS_CORRECTED,
                JOB_PUBLISHED,
                CV_UPLOADED,
                CV_DOWNLOADED,
                REJECTED_BY_HR,
                SIGNED_OUT,
            ]

    asyncio.run(check())


def test_opening_and_closing_a_job_are_told_apart() -> None:
    """A transition is its own action rather than another `job.updated`: "who
    published this opening" is a different question from "who edited it"."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(client, db)
            created = await client.post("/jobs", json=A_JOB)
            job_id = created.json()["id"]

            for status in ("OPEN", "HOLD", "OPEN", "CLOSED"):
                assert (
                    await client.patch(f"/jobs/{job_id}", json={"status": status})
                ).status_code == HTTPStatus.OK

            # OPEN is reached twice, and only the first time is a publish: coming
            # back from a pause is its own act (T36).
            assert [entry.action for entry in await _trail(db)][-4:] == [
                JOB_PUBLISHED,
                JOB_PAUSED,
                JOB_RESUMED,
                JOB_CLOSED,
            ]

    asyncio.run(check())


def test_signing_out_is_recorded_once_for_a_session_that_was_really_open() -> None:
    """A trail with sign-ins and no sign-outs cannot answer whether a session
    was still open when something happened."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(client, db)

            assert (await client.post("/auth/logout")).status_code == HTTPStatus.NO_CONTENT

            # Again, holding a token that means nothing, which is what a
            # second tab, or a cookie from last week, actually sends. The first
            # sign-out cleared this client's cookie, so without putting one
            # back the request carries no token at all and never reaches the
            # decision this is about.
            client.cookies.set(SESSION_COOKIE, "a-token-that-was-never-issued")
            # Same answer to the caller, a different one would be a way to ask
            # the API whether a token is real, and **no second row**, because
            # nothing was ended and there is nobody to name.
            assert (await client.post("/auth/logout")).status_code == HTTPStatus.NO_CONTENT

            actions = [entry.action for entry in await _trail(db)]
            assert actions == [SIGNED_IN, SIGNED_OUT]

    asyncio.run(check())


def test_nothing_in_the_trail_is_personal_data() -> None:
    """`audit_logs` is built to outlive account and candidate deletion (T30),
    which only works while it holds nothing personal. A name or a file name in
    `metadata` would quietly make that false, and `metadata` is empty because
    nothing has yet needed to write one."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified_hr(client, db)
            created = await client.post("/jobs", json=A_JOB)
            job_id = created.json()["id"]
            await client.post(
                f"/jobs/{job_id}/applications",
                files=[("files", ("priya-sharma-cv.pdf", b"%PDF-1.7\ncv\n%%EOF", PDF_TYPE))],
            )

            for entry in await _trail(db):
                written = f"{entry.action}{entry.entity_type}{entry.entity_id}{entry.metadata_}"
                assert "@" not in written
                assert "priya" not in written.lower()
                assert "northwind" not in written.lower()
                assert entry.metadata_ == {}

    asyncio.run(check())
