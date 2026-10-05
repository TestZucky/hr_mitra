"""`GET` and `PUT /jobs/{job_id}/requirements`, what an opening asks for (T13.2).

The requirements are what T17 rejects candidates against, so the parts worth
protecting are that only their owner can read or write them, that a correction
is held to the same shape a model's answer is, and that correcting them is in
the trail, a decision about a person has to be traceable to whoever set the
rule behind it.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.audit_logs.model import AuditLog
from app.features.hr_users.model import HrUser
from app.features.jobs.model import JobStatus, RequirementsStatus
from app.features.jobs.requirements import MAX_REQUIREMENTS
from app.features.jobs.resource import MAX_ALTERNATIVES
from app.features.jobs.service import REQUIREMENTS_CORRECTED
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"

A_JOB: dict[str, Any] = {
    "title": "Python Developer",
    "description": "4+ years, Python, REST APIs, Pune.",
    "department": "Engineering",
    "location": "Pune",
    "workMode": "HYBRID",
    "salaryPeriod": "YEAR",
    "salaryMin": 1800000,
    "salaryMax": 2400000,
}

# What the HR would write by hand on the screen T13.3 builds.
CORRECTED: dict[str, Any] = {
    "requirements": [
        {
            "kind": "EXPERIENCE",
            "label": "4+ years experience",
            "necessity": "REQUIRED",
            "minimumYears": 4,
        },
        {
            "kind": "SKILL",
            "label": "FastAPI, Flask or Django",
            "necessity": "REQUIRED",
            "alternatives": ["FastAPI", "Flask", "Django"],
        },
        {"kind": "SKILL", "label": "AWS", "necessity": "PREFERRED"},
    ]
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def test_a_new_job_says_its_requirements_are_not_read_yet() -> None:
    """PENDING with an empty list, which is not the same answer as READY with
    one: the screen has to be able to say "being read" rather than "asks for
    nothing"."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            response = await client.get(f"/jobs/{job_id}/requirements")

            assert response.status_code == HTTPStatus.OK
            assert response.json() == {
                "status": RequirementsStatus.PENDING,
                "requirements": [],
                "profile": None,
            }

    asyncio.run(check())


def test_the_hr_can_write_the_requirements_and_read_them_back() -> None:
    """The story's second acceptance criterion. READY afterwards, because a
    list somebody checked is the strongest state these can be in."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            written = await _put(client, job_id, CORRECTED)

            assert written.status_code == HTTPStatus.OK
            body = written.json()
            assert body["status"] == RequirementsStatus.READY
            assert [item["label"] for item in body["requirements"]] == [
                "4+ years experience",
                "FastAPI, Flask or Django",
                "AWS",
            ]
            # The fields a client did not send come back filled in rather than
            # missing, so the screen does not have to guess what a requirement
            # without `alternatives` means.
            assert body["requirements"][0]["minimumYears"] == 4
            assert body["requirements"][0]["alternatives"] == []
            assert body["requirements"][2]["minimumYears"] is None
            assert body["requirements"][1]["alternatives"] == ["FastAPI", "Flask", "Django"]

            read_back = await client.get(f"/jobs/{job_id}/requirements")
            assert read_back.json() == body

    asyncio.run(check())


def test_writing_the_same_list_twice_leaves_the_same_job() -> None:
    """Why this is a `PUT`: a save button that a flaky connection retries must
    not append or double anything."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            first = await _put(client, job_id, CORRECTED)
            second = await _put(client, job_id, CORRECTED)

            assert first.json() == second.json()

    asyncio.run(check())


def test_an_empty_list_is_an_answer_and_not_an_absence() -> None:
    """An opening that asks for nothing in particular is a real thing to say,
    and the status is what tells it apart from one nobody has read."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            written = await _put(client, job_id, {"requirements": []})

            assert written.status_code == HTTPStatus.OK
            assert written.json() == {
                "status": RequirementsStatus.READY,
                "requirements": [],
                "profile": None,
            }

    asyncio.run(check())


def test_a_correction_is_in_the_trail() -> None:
    """A rejection is traced back to the rule behind it, and the rule is traced
    back to whoever wrote it. Reading them is not recorded, that is the HR
    looking at their own dashboard."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            await _put(client, job_id, CORRECTED)
            await client.get(f"/jobs/{job_id}/requirements")

            assert await _actions(db) == ["job.created", REQUIREMENTS_CORRECTED]

    asyncio.run(check())


def test_another_hrs_requirements_are_not_readable_or_writable() -> None:
    """404 both ways, and the same 404 a job that never existed gets: these
    hold what a customer is hiring for, and confirming the id exists would be
    an answer in itself."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await client.post("/auth/logout")
            await _sign_in(client, db, email="raj@southwind.test")

            assert (await client.get(f"/jobs/{job_id}/requirements")).status_code == (
                HTTPStatus.NOT_FOUND
            )
            assert (await _put(client, job_id, CORRECTED)).status_code == HTTPStatus.NOT_FOUND

    asyncio.run(check())


def test_a_closed_job_keeps_the_requirements_it_was_closed_with() -> None:
    """A closed opening is a record of what happened. Rewriting what it asked
    for would rewrite the reason its candidates were rejected."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            await _put(client, job_id, CORRECTED)
            closed = await client.patch(f"/jobs/{job_id}", json={"status": JobStatus.CLOSED})
            assert closed.status_code == HTTPStatus.OK

            refused = await _put(client, job_id, {"requirements": []})

            assert refused.status_code == HTTPStatus.CONFLICT
            assert refused.json()["code"] == "JOB_CLOSED"
            # Still readable, and still what it was closed with.
            still_there = await client.get(f"/jobs/{job_id}/requirements")
            assert len(still_there.json()["requirements"]) == 3

    asyncio.run(check())


@pytest.mark.parametrize(
    ("body", "why"),
    [
        ({"requirements": [{"kind": "VIBES", "label": "x", "necessity": "REQUIRED"}]}, "kind"),
        ({"requirements": [{"kind": "SKILL", "label": "", "necessity": "REQUIRED"}]}, "label"),
        ({"requirements": [{"kind": "SKILL", "label": "x", "necessity": "MAYBE"}]}, "necessity"),
        (
            {
                "requirements": [
                    {
                        "kind": "EXPERIENCE",
                        "label": "x",
                        "necessity": "REQUIRED",
                        "minimumYears": -1,
                    }
                ]
            },
            "a negative minimum",
        ),
        (
            {
                "requirements": [
                    {
                        "kind": "SKILL",
                        "label": "x",
                        "necessity": "REQUIRED",
                        "alternatives": ["  "],
                    }
                ]
            },
            "a blank alternative",
        ),
        (
            {
                "requirements": [
                    {
                        "kind": "SKILL",
                        "label": "x",
                        "necessity": "REQUIRED",
                        "alternatives": ["a"] * (MAX_ALTERNATIVES + 1),
                    }
                ]
            },
            "too many alternatives",
        ),
        (
            {
                "requirements": [{"kind": "SKILL", "label": "x", "necessity": "REQUIRED"}]
                * (MAX_REQUIREMENTS + 1)
            },
            "more requirements than the extractor may produce",
        ),
        (
            {"requirements": [{"kind": "SKILL", "label": "x", "necessity": "REQUIRED", "y": 1}]},
            "a field nobody reads",
        ),
    ],
)
def test_a_list_that_cannot_be_screened_against_is_refused(body: dict[str, Any], why: str) -> None:
    """These go into the rules T17 rejects people with, so the boundary is the
    place to refuse them, not the column, which would answer with a 500."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)

            refused = await _put(client, job_id, body)

            assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, why
            # Unchanged: nothing half-applied on the way to being refused.
            unchanged = await client.get(f"/jobs/{job_id}/requirements")
            assert unchanged.json() == {
                "status": RequirementsStatus.PENDING,
                "requirements": [],
                "profile": None,
            }

    asyncio.run(check())


def test_signing_in_is_required() -> None:
    async def check() -> None:
        async with committing_api() as (client, _):
            job_id = "01a0c8b8-e4ad-76bf-a58f-4a463c1649fe"

            assert (await client.get(f"/jobs/{job_id}/requirements")).status_code == (
                HTTPStatus.UNAUTHORIZED
            )
            assert (await _put(client, job_id, CORRECTED)).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(check())


async def _sign_in(client: AsyncClient, db: AsyncSession, email: str = EMAIL) -> None:
    """An HR with a confirmed address, signed in. Committed, because the
    requests run on another connection and would otherwise see no account."""
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()

    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


async def _a_job(client: AsyncClient) -> str:
    created = await client.post("/jobs", json=A_JOB)
    assert created.status_code == HTTPStatus.CREATED
    job_id: str = created.json()["id"]
    return job_id


async def _put(client: AsyncClient, job_id: str, body: dict[str, Any]) -> Response:
    return await client.put(f"/jobs/{job_id}/requirements", json=body)


async def _actions(db: AsyncSession) -> list[str]:
    """What was recorded about the job. Signing in writes a row of its own,
    which is not what this module is about."""
    db.expire_all()  # written by another connection since this one last looked
    entries = (await db.scalars(select(AuditLog).order_by(AuditLog.id))).all()
    return [entry.action for entry in entries if entry.entity_type == "job"]


def test_the_role_profile_is_corrected_with_the_requirements() -> None:
    """2026-10-02: what the role is, beside what it requires, read from the JD
    and corrected by the HR in the same save; left out, it stays."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = await _a_job(client)
            profile = {
                "responsibilities": ["  Build REST APIs  ", ""],
                "education": "Bachelor's in CS",
                "domain": "FinTech",
                "seniority": "SENIOR",
                "employmentType": "FULL_TIME",
                "experienceMaxYears": 7,
                "languages": ["English"],
                "maxNoticeDays": 30,
            }

            written = await _put(client, job_id, {"requirements": [], "profile": profile})

            assert written.status_code == HTTPStatus.OK
            saved = written.json()["profile"]
            assert saved["responsibilities"] == ["Build REST APIs"]
            assert (saved["seniority"], saved["maxNoticeDays"]) == ("SENIOR", 30)
            again = await _put(client, job_id, {"requirements": []})
            assert again.json()["profile"] == saved
            refused = await _put(
                client, job_id, {"requirements": [], "profile": {"maxNoticeDays": 999}}
            )
            assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    asyncio.run(check())
