"""A CV that cannot be read reaches a person, not a bin (T15.2).

**The corpus criterion is met here**, and it is met with built documents rather
than real ones. Ten real CVs are ten real people's employment histories, home
addresses and phone numbers; committing them to a repository to test a parser
would be the single worst piece of data handling in this product. What the
criterion is actually about is the *shapes* real CVs come in — one column, two
columns, tables, several pages, DOCX, scanned, broken — and each of those is
built here with the trait that makes it interesting.

The rule under test is the one the whole screening engine rests on: **when the
evidence does not settle anything, a person decides.** A scan parses perfectly
and says nothing, and the wrong answer is to drop the candidate. The right one
is a REVIEW that tells the HR to open the file themselves.

`FAILED` is kept for the one case that is ours rather than the candidate's — a
row pointing at a file that is no longer in the bucket — because there the HR's
move is to upload it again.
"""

import asyncio
import zipfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from io import BytesIO
from uuid import uuid4

import pytest
from docx import Document
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.documents import MAX_DOCX_EXPANDED_BYTES
from app.core.ownership import Scope
from app.core.storage import InMemoryObjectStore
from app.features.applications import repository as applications
from app.features.applications.model import Application, ApplicationStatus
from app.features.applications.service import (
    CV_FOLDER,
    MIN_CV_CHARS,
    UNREADABLE_CV_REASON,
    extract_cv_text,
)
from app.features.cv_screenings.model import CvScreening, ScreeningDecision
from app.features.jobs import repository as jobs
from app.features.jobs.model import JobStatus
from tests.database import prepare_test_database, register_hr, transaction
from tests.pdfs import pdf, text_at

TOP = 760
LINE = 18
LEFT = 60
RIGHT = 330


@pytest.fixture(scope="module", autouse=True)
def database() -> None:
    """Skips this module, with a reason, when the stack is not up."""
    prepare_test_database()


def lines(x: int, rows: list[str]) -> list[tuple[int, int, str]]:
    return [(x, TOP - index * LINE, row) for index, row in enumerate(rows)]


# Enough words that the extracted text clears `MIN_CV_CHARS`, which is what a
# real CV does without trying.
HISTORY = [
    "Priya Sharma, Backend Engineer, Pune",
    "priya.sharma@example.test  +91 98201 34567",
    "EXPERIENCE",
    "Flipkart, 2019 to 2024. Owned the partner-facing REST API,",
    "rewrote the catalogue service in FastAPI, and tuned the",
    "PostgreSQL schema behind both of them.",
    "Browserstack, 2017 to 2019. Python services and tooling.",
]
SKILLS = ["SKILLS", "Python", "PostgreSQL", "FastAPI", "REST APIs", "Redis", "Kafka"]


def one_column_pdf() -> bytes:
    return pdf([text_at(lines(LEFT, HISTORY + SKILLS))])


def two_column_pdf() -> bytes:
    return pdf([text_at(lines(LEFT, HISTORY) + lines(RIGHT, SKILLS))])


def multi_page_pdf() -> bytes:
    return pdf([text_at(lines(LEFT, HISTORY)), text_at(lines(LEFT, SKILLS))])


def scanned_pdf() -> bytes:
    """A picture of a CV: pages, no text layer. The shape OCR would be for,
    and OCR is out of scope for V1."""
    return pdf([""])


def header_only_scan_pdf() -> bytes:
    """Worse than a clean scan, and commoner: a scanner that stamped two words
    of real text over an image. There is text, and it is not a CV."""
    return pdf([text_at([(LEFT, TOP, "Curriculum Vitae")])])


def broken_pdf() -> bytes:
    return b"%PDF-1.4\nthe rest of this file is not a PDF at all\n"


def docx_of(paragraphs: list[str], table: list[list[str]] | None = None) -> bytes:
    document = Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    if table:
        written = document.add_table(rows=len(table), cols=len(table[0]))
        for row, values in zip(written.rows, table, strict=True):
            for cell, value in zip(row.cells, values, strict=True):
                cell.text = value
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def plain_docx() -> bytes:
    return docx_of(HISTORY + SKILLS)


def table_docx() -> bytes:
    """A CV whose whole employment history is a table, which is the layout
    that loses everything if paragraphs and tables are read as two lists."""
    return docx_of(
        ["Priya Sharma, Backend Engineer, Pune", "priya.sharma@example.test"],
        [
            ["Role", "Company", "Years", "What"],
            ["Backend Engineer", "Flipkart", "2019-2024", "Partner REST API, FastAPI, PostgreSQL"],
            ["Engineer", "Browserstack", "2017-2019", "Python services and internal tooling"],
        ],
    )


def empty_docx() -> bytes:
    return docx_of([])


def zip_bomb_docx() -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"\0" * (MAX_DOCX_EXPANDED_BYTES + 1))
    return buffer.getvalue()


@dataclass(frozen=True)
class Sample:
    name: str
    data: bytes
    """What must end up on the row. `None` means the text is kept and the
    application stays in PROCESSING for T16 to carry on from."""
    decision: ScreeningDecision | None
    """A phrase the extracted text must contain, for the ones that are read."""
    contains: str | None = None


CORPUS = [
    Sample("one column", one_column_pdf(), None, "Flipkart"),
    Sample("two columns", two_column_pdf(), None, "PostgreSQL"),
    Sample("several pages", multi_page_pdf(), None, "Kafka"),
    Sample("plain DOCX", plain_docx(), None, "Browserstack"),
    Sample("DOCX of tables", table_docx(), None, "Partner REST API"),
    Sample("scanned", scanned_pdf(), ScreeningDecision.REVIEW),
    Sample("scanned with a typed header", header_only_scan_pdf(), ScreeningDecision.REVIEW),
    Sample("empty DOCX", empty_docx(), ScreeningDecision.REVIEW),
    Sample("broken PDF", broken_pdf(), ScreeningDecision.REVIEW),
    Sample("a DOCX that is a zip bomb", zip_bomb_docx(), ScreeningDecision.REVIEW),
]


@asynccontextmanager
async def worker_session() -> AsyncIterator[tuple[AsyncSession, Scope, Scope]]:
    """The session and two HRs on it, as the worker has them.

    `two_hrs()` yields scopes alone, which is all an isolation test needs.
    These tests also have to read the rows back and to hand the service the
    session it commits through — the worker's own shape — so the session is
    yielded beside the scopes rather than reached for through `Scope`, whose
    whole point is that there is no other way to run a query.
    """
    async with transaction() as db:
        yield (
            db,
            Scope(db, await register_hr(db, f"mine-{uuid4()}@northwind.test")),
            Scope(db, await register_hr(db, f"theirs-{uuid4()}@bluepeak.test")),
        )


async def an_application(scope: Scope, store: InMemoryObjectStore, data: bytes) -> Application:
    """One uploaded CV, sitting where the worker would find it."""
    job = await jobs.insert(
        scope,
        title=f"Senior Backend Engineer {uuid4()}",
        description="Python and PostgreSQL.",
        status=JobStatus.OPEN,
    )
    name = await store.put(folder=CV_FOLDER, data=data, content_type="application/pdf")
    return await applications.insert(
        scope,
        job_id=job.id,
        cv_file_name="priya.pdf",
        cv_storage_uri=name,
        cv_content_hash=uuid4().hex,
    )


@pytest.mark.parametrize("sample", CORPUS, ids=lambda sample: sample.name)
def test_the_corpus_is_read_or_reaches_a_person(sample: Sample) -> None:
    """Every shape a real CV arrives in, and what must become of it.

    The whole acceptance criterion in one table: what can be read is read, and
    what cannot goes to a human with a reason rather than being dropped or
    guessed at.
    """
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_application(mine, store, sample.data)

            await extract_cv_text(db, mine, store, application.id)

            if sample.decision is None:
                assert application.cv_parsed_text is not None
                assert sample.contains is not None
                assert sample.contains in application.cv_parsed_text
                # There is text and no decision: T16 carries on from here.
                assert application.status == ApplicationStatus.PROCESSING
                return

            screening = (await db.scalars(select(CvScreening))).one()
            assert screening.decision == sample.decision
            assert screening.application_id == application.id
            # Written for the HR to act on: open the file yourself.
            assert screening.reason == UNREADABLE_CV_REASON
            # SCREENED, not FAILED — a REVIEW is a decision, and the candidate
            # is still in the running.
            assert application.status == ApplicationStatus.SCREENED
            assert application.failure_reason is None
            assert application.cv_parsed_text is None

    asyncio.run(check())


def test_a_cv_just_under_the_floor_reaches_a_person() -> None:
    """The boundary the scan test only brackets. A page with a handful of real
    characters on it is not a CV, and screening one against an opening would be
    an answer invented out of nothing."""
    store = InMemoryObjectStore()
    barely = "a b " * (MIN_CV_CHARS // 8)

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_application(mine, store, pdf([text_at([(LEFT, TOP, barely)])]))

            await extract_cv_text(db, mine, store, application.id)

            assert application.status == ApplicationStatus.SCREENED
            assert application.cv_parsed_text is None

    asyncio.run(check())


def test_a_cv_missing_from_the_bucket_is_a_failure_not_a_review() -> None:
    """The one case that is ours rather than the candidate's. A REVIEW would
    ask the HR to open a file that is not there; FAILED tells them the one
    thing that helps, which is to send it again."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_application(mine, store, one_column_pdf())
            store.objects.clear()

            await extract_cv_text(db, mine, store, application.id)

            assert application.status == ApplicationStatus.FAILED
            assert application.failure_reason is not None
            assert "upload it again" in application.failure_reason
            assert (await db.scalars(select(CvScreening))).all() == []

    asyncio.run(check())


def test_another_hrs_cv_cannot_be_reached_by_pointing_a_task_at_it() -> None:
    """The task carries an application id and an owner, and the owner is what
    the scope applies. A task crafted with somebody else's id finds nothing —
    exactly as for an id that never existed."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, theirs):
            application = await an_application(mine, store, one_column_pdf())

            await extract_cv_text(db, theirs, store, application.id)

            assert application.status == ApplicationStatus.UPLOADED
            assert application.cv_parsed_text is None

    asyncio.run(check())


def test_a_second_run_over_a_screened_cv_changes_nothing() -> None:
    """A Redis stream redelivers a message whose worker died, so this runs
    twice. The claim is the row's own status (T11.2a): an application that has
    already been screened is not claimable, and the redelivery returns having
    done nothing rather than paying to read the same CV again."""
    store = InMemoryObjectStore()

    async def check() -> None:
        async with worker_session() as (db, mine, _):
            application = await an_application(mine, store, scanned_pdf())
            await extract_cv_text(db, mine, store, application.id)

            await extract_cv_text(db, mine, store, application.id)

            assert len((await db.scalars(select(CvScreening))).all()) == 1

    asyncio.run(check())
