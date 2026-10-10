"""JD-first openings (2026-10-05): a draft from a JD alone, the form filled in
from the one model call every JD gets, and the HR's review of it, which is
when the opening counts against the free plan and can be published."""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm import FakeLlmClient
from app.core.ownership import Scope
from app.core.pay import SalaryPeriod
from app.features.hr_users import service as hr_users
from app.features.hr_users.model import HrUser
from app.features.hr_users.service import Usage
from app.features.jobs import repository as jobs
from app.features.jobs import service
from app.features.jobs.model import JobStatus, RequirementsStatus
from app.features.jobs.requirements import (
    ExtractedRequirements,
    Necessity,
    PostingDetails,
    PostingWorkMode,
    Requirement,
    RequirementKind,
    RoleProfile,
    form_from_jd,
    unoffered_country,
    usable,
)
from tests.database import PHRASE, committing_api, prepare_test_database, register_hr, transaction

EMAIL = "asha@northwind.test"
PDF = b"%PDF-1.7\nthe job description\n%%EOF"
COOK_JD = "Home cook for a family of five in Baner, Pune. Rs 25,000 - 32,000 a month."

THE_FORM: dict[str, Any] = {
    "title": "Home Cook",
    "department": "Household Staff",
    "location": "Pune, India",
    "workMode": "ONSITE",
    "salaryPeriod": "MONTH",
    "salaryMin": 25_000,
    "salaryMax": 32_000,
    "experience": "3-6 years",
    "noticePeriod": "15 days",
}

COOK_ANSWER = ExtractedRequirements(
    requirements=[
        Requirement(
            kind=RequirementKind.EXPERIENCE,
            label="3 years as a cook",
            necessity=Necessity.REQUIRED,
            alternatives=[],
            minimum_years=3,
        ),
        Requirement(
            kind=RequirementKind.SKILL,
            label="Maharashtrian cooking",
            necessity=Necessity.REQUIRED,
            alternatives=[],
            minimum_years=None,
        ),
    ],
    profile=RoleProfile(experience_max_years=6, max_notice_days=15),
    posting=PostingDetails(
        title="Home Cook",
        department="Household Staff",
        work_mode=PostingWorkMode.ONSITE,
        city="Pune",
        salary_min=25_000,
        salary_max=32_000,
        salary_period=SalaryPeriod.MONTH,
    ),
)


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in(client: AsyncClient, db: AsyncSession) -> HrUser:
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
    return hr_user


async def _draft(client: AsyncClient) -> dict[str, Any]:
    created = await client.post("/jobs/drafts", data={"description": COOK_JD})
    assert created.status_code == HTTPStatus.CREATED
    body: dict[str, Any] = created.json()
    return body


def test_a_draft_from_typed_lines_waits_for_its_review_and_uses_up_nothing() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user = await _sign_in(client, db)

            body = await _draft(client)

            assert body["title"] == service.DRAFT_TITLE
            assert body["description"] == COOK_JD
            assert body["status"] == JobStatus.DRAFT
            assert body["reviewedAt"] is None
            assert body["requirementsStatus"] == RequirementsStatus.PENDING
            # Walked away from, it costs the free plan nothing.
            assert await hr_users.used(db, hr_user.id, Usage.JOBS) == 0

    asyncio.run(check())


def test_a_draft_from_a_file_keeps_the_file() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            created = await client.post(
                "/jobs/drafts", files={"file": ("cook.pdf", PDF, "application/pdf")}
            )

            assert created.status_code == HTTPStatus.CREATED
            assert created.json()["jdFileName"] == "cook.pdf"
            assert created.json()["reviewedAt"] is None

    asyncio.run(check())


@pytest.mark.parametrize(
    ("send", "code"),
    [
        ({"data": {"description": "   "}}, "NO_JOB_DESCRIPTION"),
        (
            {
                "data": {"description": COOK_JD},
                "files": {"file": ("cook.pdf", PDF, "application/pdf")},
            },
            "TWO_JOB_DESCRIPTIONS",
        ),
        ({"files": {"file": ("cook.txt", b"plain words", "text/plain")}}, "UNSUPPORTED_FILE_TYPE"),
    ],
    ids=["nothing", "both", "not a document"],
)
def test_a_draft_needs_one_job_description(send: dict[str, Any], code: str) -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)

            refused = await client.post("/jobs/drafts", **send)

            assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert refused.json()["code"] == code

    asyncio.run(check())


def test_the_one_read_of_the_jd_fills_in_the_drafts_form() -> None:
    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await jobs.insert(
                scope,
                title=service.DRAFT_TITLE,
                description=COOK_JD,
                status=JobStatus.DRAFT,
                reviewed=False,
            )
            llm = FakeLlmClient()
            llm.script(COOK_ANSWER)

            await service.extract_requirements(db, scope, llm, job.id)

            assert job.reviewed_at is None
            assert (job.title, job.department, job.work_mode, job.location) == (
                "Home Cook",
                "Household Staff",
                "ONSITE",
                "Pune, India",
            )
            assert (job.salary_min, job.salary_max, job.salary_period) == (25_000, 32_000, "MONTH")
            assert (job.experience, job.notice_period) == ("3-6 years", "15 days")
            assert job.requirements_status == RequirementsStatus.READY

    asyncio.run(check())


def test_a_jd_abroad_fills_in_its_country_and_currency() -> None:
    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await jobs.insert(
                scope,
                title=service.DRAFT_TITLE,
                description="Chef in Dubai, AED 8,000 a month.",
                status=JobStatus.DRAFT,
                reviewed=False,
            )
            llm = FakeLlmClient()
            llm.script(
                COOK_ANSWER.model_copy(
                    update={
                        "posting": PostingDetails(
                            city="Dubai",
                            country="AE",
                            salary_min=8_000,
                            salary_max=8_000,
                            salary_period=SalaryPeriod.MONTH,
                            currency="AED",
                        )
                    }
                )
            )

            await service.extract_requirements(db, scope, llm, job.id)

            assert (job.location, job.country, job.currency) == (
                "Dubai, United Arab Emirates",
                "AE",
                "AED",
            )
            assert (job.salary_max, job.salary_period) == (8_000, "MONTH")
            # Lakhs are rupees: the legacy columns hold nothing for dirhams.
            assert job.salary_max_lpa is None

    asyncio.run(check())


def test_a_jd_in_a_country_not_offered_is_kept_apart_for_the_hr_and_the_owner() -> None:
    """The draft's form tells the HR we will reach out once the country is
    offered (2026-10-11), and the owner counts it; the opening itself gets
    no country, city or pay from it, so nothing is filed under India."""

    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await jobs.insert(
                scope,
                title=service.DRAFT_TITLE,
                description="Sous chef in Nairobi, KES 90,000 a month.",
                status=JobStatus.DRAFT,
                reviewed=False,
            )
            llm = FakeLlmClient()
            llm.script(
                COOK_ANSWER.model_copy(
                    update={"posting": PostingDetails(city="Nairobi", country="KE")}
                )
            )

            await service.extract_requirements(db, scope, llm, job.id)

            assert (job.unoffered_country, job.country, job.location) == ("KE", None, None)
            assert await service.jds_per_unoffered_country(db) == {"KE": 1}

    asyncio.run(check())


def test_only_a_real_country_not_offered_is_kept_apart() -> None:
    assert unoffered_country(PostingDetails(country="ke")) == "KE"
    assert unoffered_country(PostingDetails(country="NZ")) is None
    assert unoffered_country(PostingDetails(country="ZZ")) is None
    assert unoffered_country(PostingDetails()) is None


def test_a_reviewed_opening_is_never_refilled_from_its_jd() -> None:
    async def check() -> None:
        async with transaction() as db:
            scope = Scope(db, await register_hr(db, EMAIL))
            job = await jobs.insert(
                scope, title="Cook", description=COOK_JD, status=JobStatus.DRAFT
            )
            llm = FakeLlmClient()
            llm.script(COOK_ANSWER)

            await service.extract_requirements(db, scope, llm, job.id)

            assert (job.title, job.department, job.salary_min) == ("Cook", None, None)

    asyncio.run(check())


def test_the_review_counts_the_opening_and_lets_it_be_published() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user = await _sign_in(client, db)
            job_id = (await _draft(client))["id"]

            early = await client.patch(f"/jobs/{job_id}", json={"status": "OPEN"})
            assert early.status_code == HTTPStatus.CONFLICT
            assert early.json()["code"] == "JOB_NOT_REVIEWED"

            reviewed = await client.post(f"/jobs/{job_id}/review", json=THE_FORM)
            assert reviewed.status_code == HTTPStatus.OK
            body = reviewed.json()
            assert body["reviewedAt"] is not None
            assert (body["title"], body["salaryMin"], body["salaryPeriod"]) == (
                "Home Cook",
                25_000,
                "MONTH",
            )
            assert await hr_users.used(db, hr_user.id, Usage.JOBS) == 1

            again = await client.post(f"/jobs/{job_id}/review", json=THE_FORM)
            assert again.status_code == HTTPStatus.CONFLICT
            assert again.json()["code"] == "JOB_ALREADY_REVIEWED"

            published = await client.patch(f"/jobs/{job_id}", json={"status": "OPEN"})
            assert published.status_code == HTTPStatus.OK

    asyncio.run(check())


def test_the_currency_follows_the_country_and_is_fixed_with_it() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = (await _draft(client))["id"]

            unknown = await client.post(
                f"/jobs/{job_id}/review", json={**THE_FORM, "country": "ZZ"}
            )
            assert unknown.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert [error["field"] for error in unknown.json()["errors"]] == ["country"]
            # The currency is the server's to set, never the caller's.
            sent = await client.post(f"/jobs/{job_id}/review", json={**THE_FORM, "currency": "USD"})
            assert sent.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

            reviewed = await client.post(
                f"/jobs/{job_id}/review",
                json={**THE_FORM, "location": "Singapore, Singapore", "country": "sg"},
            )
            assert (reviewed.json()["country"], reviewed.json()["currency"]) == ("SG", "SGD")

            assert (await client.patch(f"/jobs/{job_id}", json={"status": "OPEN"})).is_success
            moved = await client.patch(f"/jobs/{job_id}", json={"country": "IN"})
            assert moved.status_code == HTTPStatus.CONFLICT
            assert moved.json()["code"] == "JOB_PUBLISHED"

    asyncio.run(check())


def test_a_review_past_the_free_plan_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FREE_JOB_ALLOWANCE", "1")

    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            first, second = (await _draft(client))["id"], (await _draft(client))["id"]
            assert (await client.post(f"/jobs/{first}/review", json=THE_FORM)).is_success

            refused = await client.post(f"/jobs/{second}/review", json=THE_FORM)

            assert refused.status_code == HTTPStatus.FORBIDDEN
            assert refused.json()["code"] == "FREE_JOB_LIMIT_REACHED"
            assert (await client.get(f"/jobs/{second}")).json()["reviewedAt"] is None

    asyncio.run(check())


def test_a_review_with_a_backwards_band_is_refused_by_field() -> None:
    async def check() -> None:
        async with committing_api() as (client, db):
            await _sign_in(client, db)
            job_id = (await _draft(client))["id"]

            refused = await client.post(
                f"/jobs/{job_id}/review", json={**THE_FORM, "salaryMax": 20_000}
            )

            assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert [error["field"] for error in refused.json()["errors"]] == ["salaryMax"]

    asyncio.run(check())


def test_the_form_is_read_only_from_what_the_jd_says() -> None:
    nothing = form_from_jd(PostingDetails(), [], None)
    assert nothing == {}

    # "Up to" a figure is only the top, and a band past the cap is dropped.
    assert form_from_jd(
        PostingDetails(salary_max=1_800_000, salary_period=SalaryPeriod.YEAR), [], None
    ) == {"salary_min": 1_800_000, "salary_max": 1_800_000, "salary_period": "YEAR"}
    assert (
        form_from_jd(
            PostingDetails(salary_min=1, salary_max=9_000_000, salary_period=SalaryPeriod.MONTH),
            [],
            None,
        )
        == {}
    )
    # Pay in a currency other than the country's is not its band, and a
    # country not offered fills in neither its city nor its pay.
    assert form_from_jd(
        PostingDetails(
            country="AE", salary_max=50_000, salary_period=SalaryPeriod.MONTH, currency="INR"
        ),
        [],
        None,
    ) == {"country": "AE"}
    assert (
        form_from_jd(
            PostingDetails(
                city="Lagos", country="NG", salary_max=1, salary_period=SalaryPeriod.MONTH
            ),
            [],
            None,
        )
        == {}
    )
    # Amounts with no period are not a salary.
    assert form_from_jd(PostingDetails(salary_min=1, salary_max=2), [], None) == {}
    # A remote role has no city on its form.
    assert form_from_jd(
        PostingDetails(work_mode=PostingWorkMode.REMOTE, city="Pune"), [], None
    ) == {"work_mode": "REMOTE"}
    assert form_from_jd(PostingDetails(), [], {"max_notice_days": 0}) == {
        "notice_period": "Immediate"
    }


def test_an_entry_the_model_gave_years_to_is_experience() -> None:
    """ "2 years driving experience" filed as a SKILL with 2 years is an
    EXPERIENCE requirement, so the years are checked and the form shows them."""
    [stored] = usable(
        ExtractedRequirements(
            requirements=[
                Requirement(
                    kind=RequirementKind.SKILL,
                    label="driving experience",
                    necessity=Necessity.REQUIRED,
                    alternatives=[],
                    minimum_years=2,
                )
            ]
        )
    )

    assert stored["kind"] == "EXPERIENCE"
    assert form_from_jd(PostingDetails(), [stored], None) == {"experience": "2+ years"}
