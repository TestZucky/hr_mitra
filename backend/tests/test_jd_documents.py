"""What an uploaded job description is allowed to be, and what it is called.

Two rules, and both of them are security rather than bookkeeping. The type is
decided by reading the file, because the extension and the client's
`Content-Type` are typed by whoever is uploading. The name is reduced to
something safe to store and to put in a header, because it is the one piece of
the upload that a person chose.

The endpoint that applies these arrives with T09.2c.
"""

import io
import zipfile

import pytest

from app.features.jobs.documents import (
    DOCX_TYPE,
    MAX_FILE_NAME_LENGTH,
    PDF_TYPE,
    clean_file_name,
    document_type,
)

PDF = b"%PDF-1.7\nthe job description\n%%EOF"


def zipped(*entries: str) -> bytes:
    """A zip holding exactly the entries named. With `word/document.xml` that is
    a Word document; with anything else it is the thing `PK` alone would have
    waved through."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for entry in entries:
            archive.writestr(entry, "<content/>")
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (PDF, PDF_TYPE),
        (zipped("word/document.xml"), DOCX_TYPE),
        # The case the whole function exists for: whatever this is called and
        # whatever type the client claimed, it is not a document.
        (b"<html><script>alert(1)</script></html>", None),
        (b"just text", None),
        (b"\x89PNG\r\n\x1a\n", None),
        # A zip is not a Word document just because it starts with `PK` — this
        # one is a spreadsheet.
        (zipped("xl/workbook.xml"), None),
        (zipped(), None),
        # Magic bytes with nothing behind them: zipfile refuses to open it, and
        # a malformed archive is exactly what an upload endpoint gets sent.
        (b"PK\x03\x04truncated", None),
        (b"", None),
        # Not at offset 0, so not a PDF. A file can contain anything further in.
        (b"prefix%PDF-1.7", None),
    ],
)
def test_the_type_comes_from_the_content(content: bytes, expected: str | None) -> None:
    assert document_type(content) == expected


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("backend-engineer.pdf", "backend-engineer.pdf"),
        # A browser sends the name the person picked; some clients send a path.
        (r"C:\Users\asha\Desktop\jd.pdf", "jd.pdf"),
        ("/home/asha/Documents/jd.pdf", "jd.pdf"),
        # Would climb out of a directory if this were ever used as one. It never
        # is — `put()` generates the object's name — and it still does not
        # survive being one.
        ("../../etc/passwd", "passwd"),
        # Ends the filename early in a `Content-Disposition` header (T09.2d).
        ('say "hello".pdf', "say hello.pdf"),
        # Would corrupt that header outright.
        ("jd\r\n.pdf", "jd.pdf"),
        ("  jd.pdf  ", "jd.pdf"),
        ("", None),
        ("   ", None),
        ("/", None),
        (None, None),
    ],
)
def test_the_uploaded_name_is_kept_but_made_safe(given: str | None, expected: str | None) -> None:
    assert clean_file_name(given) == expected


def test_a_very_long_name_is_cut_rather_than_refused() -> None:
    """A name is not worth failing an upload over: the file is what was wanted,
    and the column is bounded like every other string here."""
    cleaned = clean_file_name("x" * 400 + ".pdf")

    assert cleaned is not None
    assert len(cleaned) == MAX_FILE_NAME_LENGTH
