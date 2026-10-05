"""The free plan's limits (decided 2026-09-27): openings, and AI phone screens.

The CV limit has its own tests beside the upload (`test_cv_upload.py`). What is
worth protecting here: an opening past the limit is refused with a message
that says so, and archiving one does not free a slot; a candidate past the AI
phone screen limit still reaches the telephonic round but is sent no link; and
a resend does not spend a second call on a candidate who already had one.

**And none of it can be got round** (2026-09-27): erasing a candidate gives
nothing back, a link a call was started on cannot be resent into a free one,
uploads sent at once cannot all fit, and resends are rate limited. **Nor by
a new account** (2026-09-28): the plan belongs to the person behind the
address, so a deleted account signed up again, or a second address for the
same inbox, finds its usage waiting.
"""

import asyncio
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import Settings
from app.core.documents import PDF_TYPE
from app.core.llm import FakeLlmClient
from app.core.ownership import Scope
from app.core.storage import InMemoryObjectStore
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.service import extract_cv_text, fail_screening
from app.features.hr_users import service as hr_users
from app.features.hr_users.email_key import normalized
from app.features.hr_users.model import HrUser
from app.features.hr_users.service import Usage
from app.features.interviews import service as interviews
from app.features.interviews.rate_limit import INTERVIEW_RESEND
from tests.database import (
    PHRASE,
    TEST_DATABASE_URL,
    TEST_REDIS_URL,
    Inbox,
    committing_api,
    post_open_job,
    prepare_test_database,
    register_hr,
    transaction,
)

EMAIL = "asha@northwind.test"
A_JOB: dict[str, Any] = {
    "title": "Staff Nurse",
    "description": "ICU staff nurse, BSc Nursing, registered with the state council.",
    "department": "Nursing",
    "location": "Jabalpur, India",
    "workMode": "ONSITE",
    "salaryPeriod": "YEAR",
    "salaryMin": 400000,
    "salaryMax": 600000,
}


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


async def _signed_in(client: AsyncClient, db: AsyncSession) -> UUID:
    hr_user_id = await register_hr(db, EMAIL, PHRASE)
    hr_user = await db.get(HrUser, hr_user_id)
    assert hr_user is not None
    hr_user.email_verified_at = datetime.now(UTC)
    await db.commit()
    signed_in = await client.post("/auth/login", json={"email": EMAIL, "password": PHRASE})
    assert signed_in.status_code == HTTPStatus.NO_CONTENT
    return hr_user_id


def test_an_opening_past_the_free_plan_is_refused_and_archiving_frees_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FREE_JOB_ALLOWANCE", "2")

    async def check() -> None:
        async with committing_api() as (client, db):
            await _signed_in(client, db)
            first = (await client.post("/jobs", json=A_JOB)).json()["id"]
            assert (await client.post("/jobs", json=A_JOB)).status_code == HTTPStatus.CREATED

            refused = await client.post("/jobs", json=A_JOB)
            assert refused.status_code == HTTPStatus.FORBIDDEN
            assert refused.json()["code"] == "FREE_JOB_LIMIT_REACHED"
            assert "2 openings" in refused.json()["detail"]

            await client.post(f"/jobs/{first}/archive")
            again = await client.post("/jobs", json=A_JOB)
            assert again.json()["code"] == "FREE_JOB_LIMIT_REACHED"

    asyncio.run(check())


def test_the_hr_reads_what_is_left_of_each_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the pages read to warn before a limit refuses something, counted
    from the same numbers the refusals are."""
    monkeypatch.setenv("FREE_CV_ALLOWANCE", "10")
    monkeypatch.setenv("FREE_JOB_ALLOWANCE", "3")
    monkeypatch.setenv("FREE_INTERVIEW_ALLOWANCE", "4")

    async def check() -> None:
        async with committing_api() as (client, db):
            await _signed_in(client, db)
            before = (await client.get("/free-plan")).json()
            await _two_in_the_telephonic_round(client, db)
            after = (await client.get("/free-plan")).json()

        assert before == {
            "cvs": {"used": 0, "allowance": 10},
            "jobs": {"used": 0, "allowance": 3},
            "aiPhoneScreens": {"used": 0, "allowance": 4},
        }
        assert after["cvs"] == {"used": 2, "allowance": 10}
        assert after["jobs"] == {"used": 1, "allowance": 3}

    asyncio.run(check())


async def _two_in_the_telephonic_round(client: AsyncClient, db: AsyncSession) -> list[UUID]:
    job_id = (await post_open_job(client, A_JOB)).json()["id"]
    uploaded = await client.post(
        f"/jobs/{job_id}/applications",
        files=[
            ("files", (name, f"%PDF-1.7 {name}\n%%EOF".encode(), PDF_TYPE))
            for name in ("priya.pdf", "rahul.pdf")
        ],
    )
    ids = [UUID(item["applicationId"]) for item in uploaded.json()["accepted"]]
    db.expire_all()
    for number, application_id in enumerate(ids):
        application = await db.get(Application, application_id)
        assert application is not None
        application.candidate_name = f"Candidate {number}"
        application.candidate_email = f"candidate{number}@example.test"
        application.status = ApplicationStatus.TELEPHONIC_ROUND
    await db.commit()
    return ids


def test_past_the_free_calls_no_link_is_sent_and_a_resend_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The candidate is in the telephonic round either way; the HR calls them."""
    monkeypatch.setenv("FREE_INTERVIEW_ALLOWANCE", "1")
    settings = Settings(
        database_url=TEST_DATABASE_URL, redis_url=TEST_REDIS_URL, free_interview_allowance=1
    )

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id = await _signed_in(client, db)
            called, over = await _two_in_the_telephonic_round(client, db)
            scope = Scope(db, hr_user_id)

            assert (
                await interviews.invite_if_due(db, scope, inbox, FakeLlmClient(), settings, called)
                is not None
            )
            assert (
                await interviews.invite_if_due(db, scope, inbox, FakeLlmClient(), settings, over)
                is None
            )
            await db.commit()
            assert len(inbox.interview_links) == 1

            refused = await client.post(f"/applications/{over}/interview")
            assert refused.status_code == HTTPStatus.FORBIDDEN
            assert refused.json()["code"] == "FREE_INTERVIEWS_USED"

            # A new link for the candidate who already had one costs nothing.
            replaced = await client.post(f"/applications/{called}/interview")
            assert replaced.status_code == HTTPStatus.CREATED

    asyncio.run(check())


def test_the_hr_can_send_a_first_link_to_a_candidate_who_got_none() -> None:
    """A candidate in the round with no link, from the candidate page's button:
    the link goes out and spends one of the free AI phone screens."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _signed_in(client, db)
            never_sent, _ = await _two_in_the_telephonic_round(client, db)

            sent = await client.post(f"/applications/{never_sent}/interview")
            assert sent.status_code == HTTPStatus.CREATED, sent.text
            assert len(inbox.interview_links) == 1
            used = (await client.get("/free-plan")).json()["aiPhoneScreens"]["used"]
            assert used == 1

    asyncio.run(check())


def test_erasing_a_candidate_gives_back_none_of_the_free_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Upload, erase, upload again was a free plan without end: the allowance
    was counted from rows that erasure deletes."""
    monkeypatch.setenv("FREE_CV_ALLOWANCE", "2")
    monkeypatch.setenv("FREE_INTERVIEW_ALLOWANCE", "1")
    settings = Settings(
        database_url=TEST_DATABASE_URL, redis_url=TEST_REDIS_URL, free_interview_allowance=1
    )

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id = await _signed_in(client, db)
            called, _ = await _two_in_the_telephonic_round(client, db)
            assert await interviews.invite_if_due(
                db, Scope(db, hr_user_id), inbox, FakeLlmClient(), settings, called
            )
            await db.commit()

            for email in ("candidate0@example.test", "candidate1@example.test"):
                erased = await client.post("/candidates/erasure", json={"email": email})
                assert erased.status_code == HTTPStatus.OK

            job_id = (await post_open_job(client, A_JOB)).json()["id"]
            refused = await client.post(
                f"/jobs/{job_id}/applications",
                files=[("files", ("again.pdf", b"%PDF-1.7 again\n%%EOF", PDF_TYPE))],
            )
            assert refused.json()["code"] == "FREE_ALLOWANCE_EXHAUSTED"
            allowance = (await client.get("/free-plan")).json()["aiPhoneScreens"]
            assert allowance == {"used": 1, "allowance": 1}

    asyncio.run(check())


def test_a_link_a_call_was_started_on_is_not_resent_for_free(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cancelling a link took it out of the count, so a started call could be
    resent into a fresh one, ten more paid sessions each time, for ever."""
    monkeypatch.setenv("FREE_INTERVIEW_ALLOWANCE", "1")
    settings = Settings(
        database_url=TEST_DATABASE_URL, redis_url=TEST_REDIS_URL, free_interview_allowance=1
    )

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            hr_user_id = await _signed_in(client, db)
            called, _ = await _two_in_the_telephonic_round(client, db)
            interview = await interviews.invite_if_due(
                db, Scope(db, hr_user_id), inbox, FakeLlmClient(), settings, called
            )
            assert interview is not None
            interview.started_at = datetime.now(UTC)
            await db.commit()

            refused = await client.post(f"/applications/{called}/interview")

            assert refused.status_code == HTTPStatus.FORBIDDEN
            assert refused.json()["code"] == "FREE_INTERVIEWS_USED"
            assert len(inbox.interview_links) == 1

    asyncio.run(check())


def test_uploads_sent_at_once_cannot_all_fit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each upload used to count, then insert: two at once both saw room."""
    monkeypatch.setenv("FREE_CV_ALLOWANCE", "2")

    async def check() -> None:
        async with committing_api() as (client, db):
            await _signed_in(client, db)
            job_id = (await post_open_job(client, A_JOB)).json()["id"]

            async def upload(batch: str) -> int:
                response = await client.post(
                    f"/jobs/{job_id}/applications",
                    files=[
                        (
                            "files",
                            (f"{batch}{n}.pdf", f"%PDF-1.7 {batch}{n}\n%%EOF".encode(), PDF_TYPE),
                        )
                        for n in range(2)
                    ],
                )
                return response.status_code

            outcomes = await asyncio.gather(*(upload(batch) for batch in "abc"))

            assert sorted(outcomes) == [
                HTTPStatus.ACCEPTED,
                HTTPStatus.FORBIDDEN,
                HTTPStatus.FORBIDDEN,
            ]

    asyncio.run(check())


class _HeldUpStore(InMemoryObjectStore):
    """A bucket that stops on the first put until the test lets it go, or fails
    it, so a test can look at the database in the middle of an upload."""

    def __init__(self, *, fail: bool = False) -> None:
        super().__init__()
        self.reached = asyncio.Event()
        self.go_on = asyncio.Event()
        self._fail = fail

    async def put(self, *, folder: str, data: bytes, content_type: str) -> str:
        self.reached.set()
        await self.go_on.wait()
        if self._fail:
            raise RuntimeError("the bucket went away")
        return await super().put(folder=folder, data=data, content_type=content_type)


async def _upload_one(client: AsyncClient, job_id: str) -> int:
    response = await client.post(
        f"/jobs/{job_id}/applications",
        files=[("files", ("held.pdf", b"%PDF-1.7 held\n%%EOF", PDF_TYPE))],
    )
    return response.status_code


def test_an_upload_in_progress_does_not_hold_the_free_plan_locked() -> None:
    """The claim's lock was held until the upload committed, a hundred puts to
    the bucket later, past the statement timeout: a second upload by the same
    person, or the worker claiming an interview for them, waited and failed."""

    async def check() -> None:
        store = _HeldUpStore()
        async with committing_api(object_store=store) as (client, db):
            await _signed_in(client, db)
            job_id = (await post_open_job(client, A_JOB)).json()["id"]
            uploading = asyncio.create_task(_upload_one(client, job_id))
            await store.reached.wait()

            engine = create_async_engine(TEST_DATABASE_URL)
            try:
                async with engine.connect() as other:
                    locked = await other.execute(
                        text("SELECT cvs_used FROM free_plan_usage FOR UPDATE NOWAIT")
                    )
                    assert locked.scalar_one() == 1
                    await other.rollback()
            finally:
                await engine.dispose()
                store.go_on.set()

            assert await uploading == HTTPStatus.ACCEPTED

    asyncio.run(check())


def test_an_upload_that_fails_part_way_gives_its_claim_back() -> None:
    async def check() -> None:
        store = _HeldUpStore(fail=True)
        store.go_on.set()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id = await _signed_in(client, db)
            job_id = (await post_open_job(client, A_JOB)).json()["id"]

            assert await _upload_one(client, job_id) == HTTPStatus.INTERNAL_SERVER_ERROR

            assert await hr_users.used(db, hr_user_id, Usage.CVS) == 0

    asyncio.run(check())


def test_an_unreadable_cv_gives_its_cv_back_and_a_retry_takes_it_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Decided 2026-09-29: a CV nothing could be read from costs the HR
    nothing, and retrying it is a new screening, refused when none are left."""
    monkeypatch.setenv("FREE_CV_ALLOWANCE", "1")

    async def check() -> None:
        store = InMemoryObjectStore()
        async with committing_api(object_store=store) as (client, db):
            hr_user_id = await _signed_in(client, db)
            scope = Scope(db, hr_user_id)
            job_id = (await post_open_job(client, A_JOB)).json()["id"]
            uploaded = await client.post(
                f"/jobs/{job_id}/applications",
                files=[("files", ("scan.pdf", b"%PDF-1.7 no text\n%%EOF", PDF_TYPE))],
            )
            scan = uploaded.json()["accepted"][0]["applicationId"]
            assert await hr_users.used(db, hr_user_id, Usage.CVS) == 1

            await extract_cv_text(db, scope, store, UUID(scan))
            await db.commit()
            assert await hr_users.used(db, hr_user_id, Usage.CVS) == 0

            retried = await client.post(f"/applications/{scan}/screening/retry")
            assert retried.status_code == HTTPStatus.ACCEPTED
            assert await hr_users.used(db, hr_user_id, Usage.CVS) == 1

            await extract_cv_text(db, scope, store, UUID(scan))
            await db.commit()
            assert await _upload_one(client, job_id) == HTTPStatus.ACCEPTED
            refused = await client.post(f"/applications/{scan}/screening/retry")
            assert refused.status_code == HTTPStatus.FORBIDDEN
            assert refused.json()["code"] == "FREE_ALLOWANCE_EXHAUSTED"
            assert await hr_users.used(db, hr_user_id, Usage.CVS) == 1

    asyncio.run(check())


def test_a_screening_that_gives_up_gives_its_cv_back_once() -> None:
    """The worker running out of retries is our failure, not the HR's, and a
    second give-up on the same row, or one on a decided row, returns nothing."""

    async def check() -> None:
        async with committing_api() as (client, db):
            hr_user_id = await _signed_in(client, db)
            scope = Scope(db, hr_user_id)
            job_id = (await post_open_job(client, A_JOB)).json()["id"]
            assert await _upload_one(client, job_id) == HTTPStatus.ACCEPTED
            application_id = await db.scalar(select(Application.id))
            assert application_id is not None

            assert await fail_screening(db, scope, application_id, "gave up") is not None
            assert await fail_screening(db, scope, application_id, "gave up") is None
            await db.commit()

            assert await hr_users.used(db, hr_user_id, Usage.CVS) == 0

    asyncio.run(check())


def test_resends_are_rate_limited() -> None:
    """Every resend is an email, to an address a CV supplied, from our domain."""

    async def check() -> None:
        inbox = Inbox()
        async with committing_api(mailer=inbox) as (client, db):
            await _signed_in(client, db)
            called, _ = await _two_in_the_telephonic_round(client, db)

            answers = [
                (await client.post(f"/applications/{called}/interview")).status_code
                for _ in range(INTERVIEW_RESEND.per_account + 1)
            ]

            assert answers[:-1] == [HTTPStatus.CREATED] * INTERVIEW_RESEND.per_account
            assert answers[-1] == HTTPStatus.TOO_MANY_REQUESTS

    asyncio.run(check())


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("Priya.Sharma+hr@Gmail.com", "priyasharma@gmail.com"),
        ("priya.sharma@googlemail.com", "priyasharma@gmail.com"),
        ("priya.sharma+jobs@northwind.test", "priya.sharma@northwind.test"),
        (" PRIYA@Northwind.Test ", "priya@northwind.test"),
    ],
)
def test_an_address_is_brought_to_one_form(address: str, expected: str) -> None:
    """Gmail ignores dots, and most providers deliver `name+anything` to
    `name`; anywhere else a dot is kept, since it may be a different inbox."""
    assert normalized(address) == expected


def test_a_second_address_for_one_inbox_shares_the_plan() -> None:
    async def check() -> None:
        async with transaction() as db:
            first = await register_hr(db, "priya.sharma@gmail.com")
            assert await hr_users.claim(db, first, Usage.CVS, 2, 2)

            second = await register_hr(db, "PriyaSharma+again@gmail.com")

            assert not await hr_users.claim(db, second, Usage.CVS, 1, 2)
            assert await hr_users.used(db, second, Usage.CVS) == 2

    asyncio.run(check())


def test_deleting_the_account_and_signing_up_again_starts_where_it_left_off() -> None:
    async def check() -> None:
        async with transaction() as db:
            gone = await register_hr(db, "rahul@northwind.test")
            assert await hr_users.claim(db, gone, Usage.AI_CALLS, 3, 5)
            account = await db.get(HrUser, gone)
            await db.delete(account)
            await db.flush()

            again = await register_hr(db, "rahul@northwind.test")

            assert await hr_users.used(db, again, Usage.AI_CALLS) == 3
            assert await hr_users.claim(db, again, Usage.AI_CALLS, 2, 5)
            assert not await hr_users.claim(db, again, Usage.AI_CALLS, 1, 5)

    asyncio.run(check())
