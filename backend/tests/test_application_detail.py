"""`GET /applications/{id}` and its CV download (T19.1).

The page this fills is the one an HR actually decides on, so what is worth
protecting is that it shows the decision **that stands** and the ones before
it. Screenings are append-only and a retry leaves the old row where it is
(T17.4), "the model used to say REJECT and now says REVIEW" is only visible if
both are shown, and only correct if the newest is picked by `created_at` rather
than by insertion order or by id.

The file is deliberately **not** in the detail response, and the test for that
is the one that would otherwise be discovered by a download button that stopped
working twenty minutes after the page loaded.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import PDF_TYPE
from app.core.storage import InMemoryObjectStore
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.service import CV_DOWNLOADED
from app.features.audit_logs.model import AuditLog
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.hr_users.model import HrUser
from tests.database import PHRASE, committing_api, post_open_job, prepare_test_database, register_hr

EMAIL = "asha@northwind.test"
OTHER_EMAIL = "raj@bluepeak.test"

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

PARSED: dict[str, Any] = {
    "name": {"value": "Priya Sharma", "evidence": "Priya Sharma"},
    "email": {"value": "priya@example.test", "evidence": "priya@example.test"},
    "phone_number": None,
    "current_role": {"value": "Backend Engineer", "evidence": "Backend Engineer at Flipkart"},
    "location": {"value": "Pune", "evidence": "Pune, Maharashtra"},
    "total_experience": {"years": 5.2, "evidence": "Flipkart, 2019 to 2024"},
    "skills": [
        {"value": "Python", "evidence": "Python, Go"},
        {"value": "PostgreSQL", "evidence": "PostgreSQL schema design"},
    ],
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _sign_in(client: AsyncClient, db: AsyncSession, *, email: str = EMAIL) -> UUID:
    hr_user_id = await register_hr(db, email, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()

    signed_in = await client.post("/auth/login", json={"email": email, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
    return hr_user_id


def screening(
    hr_user_id: UUID,
    application_id: UUID,
    decision: ScreeningDecision,
    *,
    at: datetime,
    reason: str = "because",
    matched: list[dict[str, Any]] | None = None,
) -> CvScreening:
    return CvScreening(
        hr_user_id=hr_user_id,
        application_id=application_id,
        decision=decision,
        reason=reason,
        matched_requirements=matched or [],
        model_name="fake",
        prompt_version="v1",
        created_at=at,
    )


async def _an_application(
    client: AsyncClient, db: AsyncSession, *, parsed: dict[str, Any] | None = PARSED
) -> UUID:
    """An opening with one CV on it, parsed but not yet screened.

    Returns the **id**, not the row: these tests expire the session to read
    what a request wrote, and an expired ORM object refreshes itself on the
    next attribute read, which in async SQLAlchemy has no greenlet to run in.
    """
    created = await post_open_job(client, A_JOB)
    assert created.status_code == HTTPStatus.CREATED

    uploaded = await client.post(
        f"/jobs/{created.json()['id']}/applications",
        files=[("files", ("priya.pdf", b"%PDF-1.7 a CV\n%%EOF", PDF_TYPE))],
    )
    assert uploaded.status_code == HTTPStatus.ACCEPTED
    application_id = UUID(uploaded.json()["accepted"][0]["applicationId"])

    db.expire_all()
    application = await db.get(Application, application_id)
    assert application is not None
    application.cv_parsed_data = parsed
    application.candidate_name = "Priya Sharma"
    application.candidate_email = "priya@example.test"
    application.status = ApplicationStatus.SCREENED
    await db.commit()
    return application_id


async def _detail(client: AsyncClient, application_id: UUID | str) -> Response:
    return await client.get(f"/applications/{application_id}")


class TestTheDetail:
    def test_it_carries_the_candidate_and_the_opening_they_applied_to(self) -> None:
        """The opening travels with it because this address has no job in it:
        without that a page reached here could not link back, and would need a
        second request to find out what the CV was even sent to."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)

                body = (await _detail(client, application_id)).json()

                assert body["candidateName"] == "Priya Sharma"
                assert body["cvFileName"] == "priya.pdf"
                assert body["job"]["title"] == "Senior Backend Engineer"
                assert body["candidate"]["currentRole"] == "Backend Engineer"
                assert body["candidate"]["totalExperienceYears"] == 5.2
                assert body["candidate"]["skills"] == ["Python", "PostgreSQL"]

        asyncio.run(check())

    def test_highlights_an_earlier_release_stored_are_not_published(self) -> None:
        """CVs read before one call replaced two carry `projects` and
        `achievements` in `cv_parsed_data`. The page no longer shows them, and
        the contract is built field by field, so they stay on the row and out
        of the response rather than breaking either."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(
                    client,
                    db,
                    parsed={
                        **PARSED,
                        "projects": [{"name": "Refunds rebuild", "evidence": "Led it"}],
                        "achievements": [{"kind": "HACKATHON", "description": "x"}],
                    },
                )

                response = await _detail(client, application_id)

                assert response.status_code == HTTPStatus.OK
                candidate = response.json()["candidate"]
                assert candidate["skills"] == ["Python", "PostgreSQL"]
                assert "projects" not in candidate
                assert "achievements" not in candidate

        asyncio.run(check())

    def test_the_latest_screening_is_the_one_that_stands(self) -> None:
        """**By `created_at`, not by insertion order and not by id.** Rows are
        append-only, and a uuid7 sorts by the millisecond it was made, two in
        one millisecond sort at random (T10.2)."""

        async def check() -> None:
            async with committing_api() as (client, db):
                hr_user_id = await _sign_in(client, db)
                application_id = await _an_application(client, db)
                now = datetime.now(UTC)
                # Written oldest-last on purpose, so insertion order is wrong.
                db.add(
                    screening(
                        hr_user_id, application_id, ScreeningDecision.PASS, at=now, reason="second"
                    )
                )
                db.add(
                    screening(
                        hr_user_id,
                        application_id,
                        ScreeningDecision.REJECT,
                        at=now - timedelta(minutes=5),
                        reason="first",
                    )
                )
                await db.commit()

                body = (await _detail(client, application_id)).json()

                assert body["screening"]["decision"] == ScreeningDecision.PASS
                assert body["screening"]["reason"] == "second"

        asyncio.run(check())

    def test_the_history_is_every_screening_newest_first(self) -> None:
        """A retry keeps the old decision (T17.4), and a changed answer is only
        visible if both are shown. The latest is in the history too, so a
        client rendering a timeline does not splice two fields together."""

        async def check() -> None:
            async with committing_api() as (client, db):
                hr_user_id = await _sign_in(client, db)
                application_id = await _an_application(client, db)
                now = datetime.now(UTC)
                for offset, decision in (
                    (10, ScreeningDecision.REJECT),
                    (0, ScreeningDecision.PASS),
                ):
                    db.add(
                        screening(
                            hr_user_id,
                            application_id,
                            decision,
                            at=now - timedelta(minutes=offset),
                        )
                    )
                await db.commit()

                body = (await _detail(client, application_id)).json()

                assert [item["decision"] for item in body["history"]] == ["PASS", "REJECT"]
                assert body["history"][0]["id"] == body["screening"]["id"]

        asyncio.run(check())

    def test_a_screening_carries_its_evidence_and_its_provenance(self) -> None:
        """The card renders `{label, evidence}` (T14.5), and a decision nobody
        can attribute to a prompt is one nobody can improve on (T12)."""

        async def check() -> None:
            async with committing_api() as (client, db):
                hr_user_id = await _sign_in(client, db)
                application_id = await _an_application(client, db)
                db.add(
                    screening(
                        hr_user_id,
                        application_id,
                        ScreeningDecision.PASS,
                        at=datetime.now(UTC),
                        matched=[{"label": "Python", "evidence": "Python, Go"}],
                    )
                )
                await db.commit()

                found = (await _detail(client, application_id)).json()["screening"]

                assert found["matchedRequirements"] == [
                    {"label": "Python", "evidence": "Python, Go"}
                ]
                assert found["modelName"] == "fake"
                assert found["promptVersion"] == "v1"
                assert found["createdAt"]

        asyncio.run(check())

    def test_an_unscreened_cv_is_a_real_state_and_not_an_error(self) -> None:
        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)

                body = (await _detail(client, application_id)).json()

                assert body["screening"] is None
                assert body["history"] == []

        asyncio.run(check())

    def test_a_cv_nobody_parsed_is_still_identifiable(self) -> None:
        """By its filename, as the list does (T14.4). A page that could only
        name a candidate after T16 had run would be blank for every row an HR
        looks at in the first minute after uploading."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db, parsed=None)
                db.expire_all()
                row = await db.get(Application, application_id)
                assert row is not None
                row.candidate_name = None
                await db.commit()

                body = (await _detail(client, application_id)).json()

                assert body["cvFileName"] == "priya.pdf"
                assert body["candidateName"] is None
                assert body["candidate"]["skills"] == []
                assert body["candidate"]["totalExperienceYears"] is None

        asyncio.run(check())

    def test_the_file_itself_is_not_in_the_response(self) -> None:
        """**A signed URL lasts fifteen minutes and a page can sit open far
        longer.** One minted here would be a download button that quietly stops
        working, and it would record a download nobody performed."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)

                body = (await _detail(client, application_id)).json()

                assert not [
                    key
                    for key in body
                    if "url" in key.lower() or "storage" in key.lower() or "uri" in key.lower()
                ]

        asyncio.run(check())

    def test_another_hrs_application_is_not_found(self) -> None:
        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                await client.post("/auth/logout")
                await _sign_in(client, db, email=OTHER_EMAIL)

                assert (await _detail(client, application_id)).status_code == (HTTPStatus.NOT_FOUND)

        asyncio.run(check())

    def test_one_that_never_existed_is_not_found_either(self) -> None:
        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)

                assert (await _detail(client, uuid4())).status_code == HTTPStatus.NOT_FOUND

        asyncio.run(check())

    def test_a_signed_out_caller_gets_nowhere(self) -> None:
        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                await client.post("/auth/logout")

                assert (await _detail(client, application_id)).status_code == (
                    HTTPStatus.UNAUTHORIZED
                )

        asyncio.run(check())


class TestTheCvDownload:
    def test_it_hands_back_a_link_and_a_name_to_save_it_as(self) -> None:
        store = InMemoryObjectStore()

        async def check() -> None:
            async with committing_api(object_store=store) as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)

                body = (await client.get(f"/applications/{application_id}/cv")).json()

                assert body["url"]
                assert body["fileName"] == "priya.pdf"

        asyncio.run(check())

    def test_it_is_recorded_and_the_detail_read_is_not(self) -> None:
        """**The line this endpoint exists to draw.** Looking at a dashboard is
        not an event; opening somebody's CV is, because the link outlives the
        request and the file is the personal data (D9, T30)."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)

                await _detail(client, application_id)
                db.expire_all()
                assert (
                    await db.scalars(select(AuditLog).where(AuditLog.action == CV_DOWNLOADED))
                ).all() == []

                await client.get(f"/applications/{application_id}/cv")

                db.expire_all()
                entry = (
                    await db.scalars(select(AuditLog).where(AuditLog.action == CV_DOWNLOADED))
                ).one()
                assert entry.entity_id == application_id
                assert entry.entity_type == "application"
                assert entry.ip_address

        asyncio.run(check())

    def test_another_hrs_cv_cannot_be_downloaded(self) -> None:
        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                await client.post("/auth/logout")
                await _sign_in(client, db, email=OTHER_EMAIL)

                response = await client.get(f"/applications/{application_id}/cv")

                assert response.status_code == HTTPStatus.NOT_FOUND
                db.expire_all()
                assert (
                    await db.scalars(select(AuditLog).where(AuditLog.action == CV_DOWNLOADED))
                ).all() == []

        asyncio.run(check())


class TestTheDecision:
    """`PUT /applications/{id}/decision`, Move to Interview and Reject (T19.2).

    **The conflict check is the whole of it.** The same HR may have a candidate
    open in two tabs, or on a laptop and a phone. Without the check the second
    decision overwrites the first silently, and the person who made the first
    one never finds out, which for "reject this candidate" is the worst
    possible thing to lose quietly.
    """

    async def decide(
        self,
        client: AsyncClient,
        application_id: UUID,
        decision: str,
        updated_at: str,
    ) -> Response:
        return await client.put(
            f"/applications/{application_id}/decision",
            json={"decision": decision, "expectedUpdatedAt": updated_at},
        )

    def test_a_cv_still_being_screened_cannot_be_decided_about(self) -> None:
        """Until the worker has read it there is no name, no screening and
        nothing to decide from, a verdict then is a guess. The page hides the
        buttons; this is the API holding the same line."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                row = await db.get(Application, application_id)
                assert row is not None
                row.status = ApplicationStatus.PROCESSING
                await db.commit()
                seen = (await _detail(client, application_id)).json()

                response = await self.decide(
                    client, application_id, "SHORTLISTED", seen["updatedAt"]
                )

                assert response.status_code == HTTPStatus.CONFLICT
                assert response.json()["code"] == "ALREADY_SCREENING"
                db.expire_all()
                after = await db.get(Application, application_id)
                assert after is not None
                assert after.status == ApplicationStatus.PROCESSING

        asyncio.run(check())

    def test_a_candidate_goes_to_the_telephonic_round_then_shortlisted(
        self,
    ) -> None:
        """D23: the two steps a person takes a candidate through, in order."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                seen = (await _detail(client, application_id)).json()

                phoned = await self.decide(
                    client, application_id, "TELEPHONIC_ROUND", seen["updatedAt"]
                )
                assert phoned.status_code == HTTPStatus.OK
                assert phoned.json()["status"] == ApplicationStatus.TELEPHONIC_ROUND

                met = await self.decide(
                    client, application_id, "SHORTLISTED", phoned.json()["updatedAt"]
                )
                assert met.status_code == HTTPStatus.OK
                db.expire_all()
                row = await db.get(Application, application_id)
                assert row is not None
                assert row.status == ApplicationStatus.SHORTLISTED

        asyncio.run(check())

    def test_shortlisting_is_not_a_step_from_the_ai_analysis(self) -> None:
        """Nobody skips the telephonic round, and nothing moves on from the
        last step or from a rejection."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                seen = (await _detail(client, application_id)).json()

                skipped = await self.decide(
                    client, application_id, "SHORTLISTED", seen["updatedAt"]
                )
                assert skipped.status_code == HTTPStatus.CONFLICT
                assert skipped.json()["code"] == "NOT_A_NEXT_STEP"

                rejected = await self.decide(client, application_id, "REJECTED", seen["updatedAt"])
                again = await self.decide(
                    client, application_id, "TELEPHONIC_ROUND", rejected.json()["updatedAt"]
                )
                assert again.status_code == HTTPStatus.CONFLICT
                assert again.json()["code"] == "NOT_A_NEXT_STEP"
                # Their own rejection is not the AI's to overrule.
                undone = await self.decide(
                    client, application_id, "SHORTLISTED", rejected.json()["updatedAt"]
                )
                assert undone.status_code == HTTPStatus.CONFLICT
                assert undone.json()["code"] == "NOT_A_NEXT_STEP"

        asyncio.run(check())

    def test_the_hr_may_overrule_the_ai_analysis_into_the_telephonic_round(self) -> None:
        """A REJECT is the AI's advice, not the last word (2026-09-29): the HR
        may move the candidate on, and it is recorded as an override. There is
        still no second rejection to record."""

        async def check() -> None:
            async with committing_api() as (client, db):
                hr_user_id = await _sign_in(client, db)
                application_id = await _an_application(client, db)
                db.add(
                    screening(
                        hr_user_id, application_id, ScreeningDecision.REJECT, at=datetime.now(UTC)
                    )
                )
                await db.commit()
                seen = (await _detail(client, application_id)).json()

                again = await self.decide(client, application_id, "REJECTED", seen["updatedAt"])
                assert again.status_code == HTTPStatus.CONFLICT
                assert again.json()["code"] == "AI_REJECTED"
                assert seen["overriddenAt"] is None

                moved = await self.decide(
                    client, application_id, "TELEPHONIC_ROUND", seen["updatedAt"]
                )

                assert moved.status_code == HTTPStatus.OK
                assert moved.json()["status"] == ApplicationStatus.TELEPHONIC_ROUND
                assert moved.json()["overriddenAt"] is not None
                db.expire_all()
                actions = (
                    await db.scalars(
                        select(AuditLog.action).where(AuditLog.entity_id == application_id)
                    )
                ).all()
                assert "application.ai_rejection_overridden" in actions
                assert "application.moved_to_telephonic_round" not in actions

        asyncio.run(check())

    def test_rejecting_a_candidate_records_who_decided(self) -> None:
        """The number that says whether this product is throwing people away is
        read off this trail, by matching on the action."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                seen = (await _detail(client, application_id)).json()

                await self.decide(client, application_id, "REJECTED", seen["updatedAt"])

                db.expire_all()
                entry = (
                    await db.scalars(
                        select(AuditLog).where(AuditLog.action == "application.rejected")
                    )
                ).one()
                assert entry.entity_id == application_id
                assert entry.hr_user_id is not None
                assert entry.ip_address

        asyncio.run(check())

    def test_a_second_tab_deciding_on_a_stale_copy_is_refused(self) -> None:
        """**The reason `expectedUpdatedAt` is in the body.** Both tabs read the
        same candidate; the first decides; the second must be told rather than
        silently winning."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                first_tab = (await _detail(client, application_id)).json()
                second_tab = (await _detail(client, application_id)).json()
                assert first_tab["updatedAt"] == second_tab["updatedAt"]

                await self.decide(
                    client, application_id, "TELEPHONIC_ROUND", first_tab["updatedAt"]
                )
                response = await self.decide(
                    client, application_id, "REJECTED", second_tab["updatedAt"]
                )

                assert response.status_code == HTTPStatus.CONFLICT
                assert response.json()["code"] == "STALE_APPLICATION"
                # And the first decision stands, rather than half of each.
                db.expire_all()
                row = await db.get(Application, application_id)
                assert row is not None
                assert row.status == ApplicationStatus.TELEPHONIC_ROUND

        asyncio.run(check())

    def test_the_answer_carries_a_token_the_next_decision_can_use(self) -> None:
        """Otherwise every decision would have to be followed by a re-read
        before the HR could change their mind."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                seen = (await _detail(client, application_id)).json()

                after = (
                    await self.decide(client, application_id, "TELEPHONIC_ROUND", seen["updatedAt"])
                ).json()
                changed_mind = await self.decide(
                    client, application_id, "REJECTED", after["updatedAt"]
                )

                assert after["updatedAt"] != seen["updatedAt"]
                assert changed_mind.status_code == HTTPStatus.OK
                assert changed_mind.json()["status"] == ApplicationStatus.REJECTED

        asyncio.run(check())

    def test_a_screening_written_since_the_page_loaded_makes_a_decision_stale(self) -> None:
        """`updated_at` is the token rather than a version column precisely
        because it moves for *any* write to the row. An HR deciding on a copy
        that predates the screening is deciding on something they have not
        seen."""

        async def check() -> None:
            async with committing_api() as (client, db):
                hr_user_id = await _sign_in(client, db)
                application_id = await _an_application(client, db)
                seen = (await _detail(client, application_id)).json()

                db.expire_all()
                row = await db.get(Application, application_id)
                assert row is not None
                row.candidate_name = "Priya S."
                db.add(
                    screening(
                        hr_user_id,
                        application_id,
                        ScreeningDecision.REJECT,
                        at=datetime.now(UTC),
                    )
                )
                await db.commit()

                response = await self.decide(
                    client, application_id, "SHORTLISTED", seen["updatedAt"]
                )

                assert response.status_code == HTTPStatus.CONFLICT

        asyncio.run(check())

    def test_the_pipeline_statuses_cannot_be_set_by_hand(self) -> None:
        """**A decision endpoint is not a way back into PROCESSING.** The two
        values an HR may set are their own; the other four are the pipeline's
        to write, and the enum is what keeps them apart."""

        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                seen = (await _detail(client, application_id)).json()

                for forbidden in ("PROCESSING", "SCREENED", "UPLOADED", "FAILED"):
                    response = await self.decide(
                        client, application_id, forbidden, seen["updatedAt"]
                    )
                    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, forbidden

        asyncio.run(check())

    def test_the_answer_carries_the_screening_so_the_page_needs_no_second_read(self) -> None:
        async def check() -> None:
            async with committing_api() as (client, db):
                hr_user_id = await _sign_in(client, db)
                application_id = await _an_application(client, db)
                db.add(
                    screening(
                        hr_user_id, application_id, ScreeningDecision.REVIEW, at=datetime.now(UTC)
                    )
                )
                await db.commit()
                seen = (await _detail(client, application_id)).json()

                after = (
                    await self.decide(client, application_id, "TELEPHONIC_ROUND", seen["updatedAt"])
                ).json()

                # Moved on by the HR, so it reads as the pass it now is.
                assert after["screening"]["decision"] == ScreeningDecision.PASS
                assert after["job"]["title"] == "Senior Backend Engineer"

        asyncio.run(check())

    def test_another_hrs_candidate_cannot_be_decided_about(self) -> None:
        async def check() -> None:
            async with committing_api() as (client, db):
                await _sign_in(client, db)
                application_id = await _an_application(client, db)
                seen = (await _detail(client, application_id)).json()
                await client.post("/auth/logout")
                await _sign_in(client, db, email=OTHER_EMAIL)

                response = await self.decide(client, application_id, "REJECTED", seen["updatedAt"])

                assert response.status_code == HTTPStatus.NOT_FOUND
                db.expire_all()
                row = await db.get(Application, application_id)
                assert row is not None
                assert row.status == ApplicationStatus.SCREENED

        asyncio.run(check())
