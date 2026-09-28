"""Reading the text out of a CV (T15.1).

Two things here are worth a test and the rest is bookkeeping.

**Layout order**, because it is the whole reason a library was chosen at all.
A two-column CV read straight across the gutter interleaves two jobs into
nonsense, and a DOCX whose employment history is a table loses the history
entirely if paragraphs and tables are read as separate lists. Both of those are
the obvious implementation, and both are wrong.

**What a hostile file does**, because every byte here came from a stranger. A
CV can be malformed, encrypted, or a few kilobytes of zip declaring forty
megabytes of XML. None of those may reach the HR as a stack trace, and none of
them may be allowed to do the work they are asking for.

The PDFs are built by hand (`tests/pdfs.py`) so the tests own the coordinates;
the DOCX files are built with `python-docx`, which is the library under test
only for parsing, what is being checked is this module's walk of the body.
"""

import asyncio
import sys
import zipfile
import zlib
from io import BytesIO

import pytest
from docx import Document
from docx.document import Document as DocxDocument

from app.core.documents import (
    DOCX_TYPE,
    ENCRYPTED,
    MALFORMED,
    MAX_DOCX_EXPANDED_BYTES,
    MAX_PDF_PAGES,
    MAX_PDF_PARSE_MEMORY_BYTES,
    MAX_TEXT_CHARS,
    PDF_TYPE,
    TIMED_OUT,
    TOO_LARGE_EXPANDED,
    UNSUPPORTED,
    UnreadableDocument,
    docx_to_text,
    extract_text,
    pdf_to_text,
)
from tests.pdfs import pdf, text_at

# Where a two-column CV puts its columns, in PDF points from the left edge.
LEFT_COLUMN = 60
RIGHT_COLUMN = 330
TOP = 760
LINE_HEIGHT = 18


def column(x: int, lines: list[str]) -> list[tuple[int, int, str]]:
    """One column of text running down the page from `TOP`."""
    return [(x, TOP - index * LINE_HEIGHT, line) for index, line in enumerate(lines)]


def a_cv() -> DocxDocument:
    document = Document()
    document.add_paragraph("Priya Sharma")
    return document


def as_bytes(document: DocxDocument) -> bytes:
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


class TestPdf:
    def test_the_text_comes_out(self) -> None:
        text = pdf_to_text(pdf([text_at(column(LEFT_COLUMN, ["Priya Sharma", "Pune"]))]))

        assert "Priya Sharma" in text
        assert "Pune" in text

    def test_two_columns_are_read_down_and_not_across(self) -> None:
        """**The reason `LAParams` is passed at all.** Sorting runs by position
        reads line one of both columns, then line two of both, so "Backend
        Engineer" is followed by "Python" and a CV becomes two jobs shuffled
        together. What is asserted is that each column arrives whole."""
        experience = ["EXPERIENCE", "Backend Engineer", "Flipkart, 2019-2024"]
        skills = ["SKILLS", "Python", "PostgreSQL"]

        text = pdf_to_text(
            pdf([text_at(column(LEFT_COLUMN, experience) + column(RIGHT_COLUMN, skills))])
        )

        flattened = [line for line in text.splitlines() if line.strip()]
        assert flattened[: len(experience)] == experience
        assert flattened[len(experience) : len(experience) + len(skills)] == skills

    def test_every_page_is_read(self) -> None:
        pages = [text_at([(LEFT_COLUMN, TOP, f"page {number}")]) for number in range(3)]

        text = pdf_to_text(pdf(pages))

        assert [line for line in text.splitlines() if line.strip()] == [
            "page 0",
            "page 1",
            "page 2",
        ]

    def test_reading_stops_at_the_page_cap(self) -> None:
        """A CV is one to three pages. Past the cap it is not a CV, and reading
        it is work with no ceiling, which is the shape of every parser
        denial-of-service there has ever been."""
        pages = [
            text_at([(LEFT_COLUMN, TOP, f"page {number}")]) for number in range(MAX_PDF_PAGES + 5)
        ]

        text = pdf_to_text(pdf(pages))

        assert f"page {MAX_PDF_PAGES - 1}" in text
        assert f"page {MAX_PDF_PAGES}" not in text

    def test_a_scanned_cv_is_empty_rather_than_an_error(self) -> None:
        """A picture of a CV parses perfectly and says nothing. OCR is out of
        scope for V1, so the honest answer is no text, and it is T15.2, not
        this module, that decides what no text means."""
        # A page with a MediaBox and no content stream at all: pages, no text.
        text = pdf_to_text(pdf([""]))

        assert text.strip() == ""

    def test_a_malformed_pdf_is_unreadable_rather_than_a_crash(self) -> None:
        with pytest.raises(UnreadableDocument) as refused:
            pdf_to_text(b"%PDF-1.4\nthis is not a PDF past the first line")

        assert refused.value.reason == MALFORMED

    def test_an_encrypted_pdf_says_so(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A candidate sending a password-protected CV is a thing that happens,
        and it is worth counting separately from a file that is simply broken.

        Raised through the library rather than built by hand: a genuinely
        encrypted PDF needs the standard security handler, which is a lot of
        bytes to write to prove one `except` clause reaches its `raise`.
        """
        from pdfminer.pdfdocument import PDFPasswordIncorrect

        def refuse(*_: object, **__: object) -> str:
            raise PDFPasswordIncorrect

        monkeypatch.setattr("app.core.documents.pdf_text", refuse)

        with pytest.raises(UnreadableDocument) as refused:
            pdf_to_text(b"%PDF-1.4 anything")

        assert refused.value.reason == ENCRYPTED


class TestDocx:
    def test_paragraphs_and_tables_keep_the_order_they_were_written_in(self) -> None:
        """**Not `doc.paragraphs` then `doc.tables`.** Those are two lists, so
        reading them in turn moves every table to the end, and a CV whose
        employment history is a table becomes a header followed by everything
        else, with the history after the referees."""
        document = a_cv()
        table = document.add_table(rows=1, cols=2)
        table.rows[0].cells[0].text = "Backend Engineer"
        table.rows[0].cells[1].text = "Flipkart"
        document.add_paragraph("Referees on request")

        lines = docx_to_text(as_bytes(document)).splitlines()

        assert lines == ["Priya Sharma", "Backend Engineer\tFlipkart", "Referees on request"]

    def test_a_table_row_stays_on_one_line(self) -> None:
        """What reads this next is a language model, and a row split across
        three lines is three unrelated facts rather than one job."""
        document = a_cv()
        table = document.add_table(rows=2, cols=3)
        for row, values in zip(
            table.rows,
            [("Role", "Company", "Years"), ("Backend Engineer", "Flipkart", "2019-2024")],
            strict=True,
        ):
            for cell, value in zip(row.cells, values, strict=True):
                cell.text = value

        lines = docx_to_text(as_bytes(document)).splitlines()

        assert "Backend Engineer\tFlipkart\t2019-2024" in lines

    def test_the_naive_reading_really_would_lose_the_table(self) -> None:
        """The test above passes trivially if tables are rare. This is the one
        that says the ordering walk is load-bearing: the obvious
        implementation drops this content entirely."""
        document = a_cv()
        document.add_table(rows=1, cols=1).rows[0].cells[0].text = "Flipkart"
        data = as_bytes(document)

        naive = [paragraph.text for paragraph in Document(BytesIO(data)).paragraphs]

        assert "Flipkart" not in naive
        assert "Flipkart" in docx_to_text(data)

    def test_an_empty_paragraph_is_dropped_rather_than_padding_the_text(self) -> None:
        document = a_cv()
        document.add_paragraph("")
        document.add_paragraph("   ")
        document.add_paragraph("Pune")

        assert docx_to_text(as_bytes(document)).splitlines() == ["Priya Sharma", "Pune"]

    def test_a_zip_that_expands_past_the_cap_is_refused_unread(self) -> None:
        """Forty kilobytes on disk declaring forty megabytes of XML. Refused
        from the archive's index, so **nothing is decompressed to find out**,
        which is the entire point of the check."""
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", b"\0" * (MAX_DOCX_EXPANDED_BYTES + 1))
        bomb = buffer.getvalue()
        assert len(bomb) < 1024 * 1024, "the point is that it is small on disk"

        with pytest.raises(UnreadableDocument) as refused:
            docx_to_text(bomb)

        assert refused.value.reason == TOO_LARGE_EXPANDED

    def test_a_zip_that_is_not_a_document_is_unreadable(self) -> None:
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("not-a-document.txt", "hello")

        with pytest.raises(UnreadableDocument) as refused:
            docx_to_text(buffer.getvalue())

        assert refused.value.reason == MALFORMED

    def test_a_truncated_docx_is_unreadable_rather_than_a_crash(self) -> None:
        truncated = as_bytes(a_cv())[:200]

        with pytest.raises(UnreadableDocument) as refused:
            docx_to_text(truncated)

        assert refused.value.reason == MALFORMED


class TestExtractText:
    """The async wrapper: the type it dispatches on, the cap and the clock."""

    def test_it_reads_both_kinds(self) -> None:
        async def check() -> None:
            from_pdf = await extract_text(
                pdf([text_at([(LEFT_COLUMN, TOP, "Priya Sharma")])]), PDF_TYPE
            )
            from_docx = await extract_text(as_bytes(a_cv()), DOCX_TYPE)

            assert "Priya Sharma" in from_pdf
            assert "Priya Sharma" in from_docx

        asyncio.run(check())

    def test_the_text_is_capped(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A bound on what goes into a database column and later into a model's
        context, whatever the document claims to be."""
        monkeypatch.setattr(
            "app.core.documents.docx_to_text", lambda _: "x" * (MAX_TEXT_CHARS + 500)
        )

        async def check() -> None:
            assert len(await extract_text(b"anything", DOCX_TYPE)) == MAX_TEXT_CHARS

        asyncio.run(check())

    def test_a_parse_that_will_not_finish_is_given_up_on(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The backstop under the page and size caps. It bounds the *task*, not
        the thread, Python cannot interrupt running code, so what this proves
        is that the CV reaches the HR as unreadable rather than the worker
        waiting on it forever."""
        import time

        def never_finishes(_: bytes) -> str:
            time.sleep(5)
            return ""

        monkeypatch.setattr("app.core.documents.EXTRACTION_TIMEOUT_SECONDS", 0.05)
        monkeypatch.setattr("app.core.documents.docx_to_text", never_finishes)

        async def check() -> None:
            with pytest.raises(UnreadableDocument) as refused:
                await extract_text(b"anything", DOCX_TYPE)
            assert refused.value.reason == TIMED_OUT

        asyncio.run(check())

    @pytest.mark.skipif(sys.platform != "linux", reason="only Linux enforces RLIMIT_AS")
    def test_a_pdf_that_expands_past_its_memory_is_refused_and_nothing_else_dies(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A content stream compressed twice: a few kilobytes that pdfminer
        would expand in one go to more than the parse may hold. Refused as one
        unreadable CV, where in-process it was the worker killed, and every
        other HR's screening with it. The ceiling is lowered so the bomb can be
        built in a second; the mechanism is the same."""
        ceiling = 128 * 1024 * 1024
        monkeypatch.setattr("app.core.documents.MAX_PDF_PARSE_MEMORY_BYTES", ceiling)
        inner = zlib.compressobj(1)
        chunk = b"\0" * (1024 * 1024)
        once = b"".join(inner.compress(chunk) for _ in range(2 * ceiling // len(chunk)))
        once += inner.flush()
        bomb = pdf([zlib.compress(once)], filters="/Filter [/FlateDecode /FlateDecode]")
        assert len(bomb) < 1024 * 1024, "the point is that it is small on disk"

        async def check() -> None:
            with pytest.raises(UnreadableDocument) as refused:
                await extract_text(bomb, PDF_TYPE)
            assert refused.value.reason == TOO_LARGE_EXPANDED

        asyncio.run(check())

    def test_a_real_cv_parses_well_inside_the_memory_ceiling(self) -> None:
        """The other side of the ceiling: thirty pages of text, the most a PDF
        is read to, parse under the limit production runs with."""
        assert MAX_PDF_PARSE_MEMORY_BYTES >= 256 * 1024 * 1024
        lines = [f"Line {n} of a long CV, Python, SQL, Kubernetes" for n in range(40)]
        pages = [text_at(column(LEFT_COLUMN, lines)) for _ in range(MAX_PDF_PAGES)]

        async def check() -> None:
            assert "Kubernetes" in await extract_text(pdf(pages), PDF_TYPE)

        asyncio.run(check())

    def test_a_pdf_parse_that_will_not_finish_is_killed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A PDF is parsed in a child, so the clock stops the work itself, not
        just the wait for it."""
        monkeypatch.setattr("app.core.documents.EXTRACTION_TIMEOUT_SECONDS", 0.001)

        async def check() -> None:
            with pytest.raises(UnreadableDocument) as refused:
                await extract_text(pdf([text_at([(LEFT_COLUMN, TOP, "Priya")])]), PDF_TYPE)
            assert refused.value.reason == TIMED_OUT

        asyncio.run(check())

    def test_a_type_nothing_reads_is_refused_rather_than_guessed_at(self) -> None:
        """Only the two types `document_type` admits ever get this far, so this
        is a programming error, but it is one that must not be silent."""

        async def check() -> None:
            with pytest.raises(UnreadableDocument) as refused:
                await extract_text(b"anything", "image/png")
            assert refused.value.reason == UNSUPPORTED

        asyncio.run(check())
