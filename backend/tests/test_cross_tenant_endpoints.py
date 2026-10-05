"""Every endpoint that takes an id, asked for somebody else's (T29.4a).

The existing isolation tests ask what `Scope` does. This asks what the **API**
does, which is the only question an attacker gets to ask: sign in as one HR,
send another HR's ids, and see what comes back.

**404 everywhere, never 403.** A "not yours" would confirm the row exists, so a
caller must not be able to tell one they may not see from one that was never
there. That is the codebase's rule and this is where it is checked.

Both HRs are verified first, on purpose. Four of these endpoints refuse an
unconfirmed address with a 403 before they look at ownership at all, so
without that, half this module would pass for the wrong reason and keep passing
if the owner filter were removed.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.features.admin.routes import require_owner
from app.features.admin.routes import router as admin_router
from app.features.hr_users.model import HrUser
from app.main import create_app
from tests.database import PHRASE, committing_api, post_open_job, prepare_test_database, register_hr

OWNER = "asha@northwind.test"
INTRUDER = "raj@bluepeak.test"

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

A_CV = ("files", ("priya.pdf", b"%PDF-1.7 a CV\n%%EOF", PDF_TYPE))
A_JD = ("file", ("jd.pdf", b"%PDF-1.7 a job description\n%%EOF", PDF_TYPE))


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _verified(db: AsyncSession, email: str) -> UUID:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    return hr_user_id


async def _sign_in(client: AsyncClient, email: str) -> None:
    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT


async def _owners_ids(client: AsyncClient) -> tuple[str, str]:
    """A job and an application belonging to whoever is signed in."""
    created = await post_open_job(client, A_JOB)
    assert created.status_code == HTTPStatus.CREATED
    job_id = created.json()["id"]

    uploaded = await client.post(f"/jobs/{job_id}/applications", files=[A_CV])
    assert uploaded.status_code == HTTPStatus.ACCEPTED
    return job_id, uploaded.json()["accepted"][0]["applicationId"]


def _attacks(job_id: str, application_id: str) -> list[tuple[str, str, dict[str, Any]]]:
    """Every endpoint that takes an id, with a body valid enough that ownership
    is the only thing left to refuse it."""
    return [
        ("GET", f"/jobs/{job_id}", {}),
        ("PATCH", f"/jobs/{job_id}", {"json": {"title": "Renamed by somebody else"}}),
        ("PUT", f"/jobs/{job_id}/jd", {"files": [A_JD]}),
        ("GET", f"/jobs/{job_id}/jd", {}),
        ("GET", f"/jobs/{job_id}/requirements", {}),
        (
            "PUT",
            f"/jobs/{job_id}/requirements",
            {
                "json": {
                    "requirements": [{"kind": "SKILL", "label": "Python", "necessity": "REQUIRED"}]
                }
            },
        ),
        ("POST", f"/jobs/{job_id}/applications", {"files": [A_CV]}),
        ("GET", f"/jobs/{job_id}/applications", {}),
        ("GET", f"/jobs/{job_id}/applications/stats", {}),
        ("GET", f"/applications/{application_id}", {}),
        ("GET", f"/applications/{application_id}/cv", {}),
        (
            "PUT",
            f"/applications/{application_id}/decision",
            {
                "json": {
                    "decision": "SHORTLISTED",
                    # Any timestamp: the row is not the caller's, so it is
                    # never reached and the optimistic check never runs.
                    "expectedUpdatedAt": "2026-09-23T00:00:00Z",
                }
            },
        ),
        ("POST", f"/applications/{application_id}/screening/retry", {"content": b""}),
    ]


def test_no_endpoint_hands_over_another_hrs_row() -> None:
    """The sweep. Every id-taking endpoint, called by somebody who owns
    nothing, against ids that really exist."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified(db, OWNER)
            await _verified(db, INTRUDER)

            await _sign_in(client, OWNER)
            job_id, application_id = await _owners_ids(client)

            await _sign_in(client, INTRUDER)

            leaked = []
            for method, path, kwargs in _attacks(job_id, application_id):
                response = await client.request(method, path, **kwargs)
                if response.status_code != HTTPStatus.NOT_FOUND:
                    leaked.append(f"{method} {path} -> {response.status_code}")

            assert not leaked, "these did not answer 404: " + "; ".join(leaked)

    asyncio.run(check())


def test_an_id_that_never_existed_is_indistinguishable_from_one_that_is_not_yours() -> None:
    """The other half of answering 404. If a real-but-foreign id and an invented
    one gave different answers, the pair of them would be an existence oracle,
    which is what the 404 rule exists to prevent."""

    async def check() -> None:
        async with committing_api() as (client, db):
            await _verified(db, OWNER)
            await _verified(db, INTRUDER)

            await _sign_in(client, OWNER)
            job_id, application_id = await _owners_ids(client)

            await _sign_in(client, INTRUDER)

            real = _attacks(job_id, application_id)
            fake = _attacks(str(uuid4()), str(uuid4()))
            for (method, path, kwargs), (_, fake_path, fake_kwargs) in zip(real, fake, strict=True):
                theirs = await client.request(method, path, **kwargs)
                nobodys = await client.request(method, fake_path, **fake_kwargs)
                assert theirs.status_code == nobodys.status_code, f"{method} {path}"
                assert theirs.json()["code"] == nobodys.json()["code"], f"{method} {path}"

    asyncio.run(check())


def test_admin_is_the_one_allowed_crossing_and_only_for_an_owner() -> None:
    """**`/admin` reads across HRs on purpose** (T41, D19), the one exception
    to everything above, named here rather than slipping past it. What keeps it
    an exception is `require_owner`, set on the router so no endpoint added to
    it can arrive without it; and nothing outside `/admin` may carry it, since
    anything that does is reading across HRs somewhere nobody looks."""
    assert any(dependency.dependency is require_owner for dependency in admin_router.dependencies)

    for route in create_app().routes:
        if not isinstance(route, APIRoute):
            continue
        guarded = any(dependency.dependency is require_owner for dependency in route.dependencies)
        assert guarded == route.path.startswith("/admin"), route.path
