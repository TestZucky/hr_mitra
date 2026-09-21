"""What an uploaded job description is allowed to be, and what it is called.

In `jobs` because it is the only feature that takes a file. It moves to
`app/core/` when T14 accepts CVs the same way — which it will, with the same two
types.
"""

import zipfile
from io import BytesIO

PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"

PDF_TYPE = "application/pdf"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# The one entry every Word document has and no other kind of zip does.
DOCX_MARKER = "word/document.xml"

# Longer than any name a person types, and the limit most filesystems have had
# for decades. Bounded because it is stored and shown, like every other string.
MAX_FILE_NAME_LENGTH = 255


def document_type(data: bytes) -> str | None:
    """What `data` actually is, or `None` if it is neither of the two allowed.

    **From the content, never the extension or the client's `Content-Type`.**
    Both of those are typed by whoever is uploading: a `.pdf` that is really an
    HTML page would otherwise be stored as a PDF and handed back with a type
    that makes a browser render it — in a signed URL on Google's domain, which
    is not somewhere this product should be able to publish a page.

    Allow-list, so a format nobody has thought about is refused rather than
    accepted by default.
    """
    if data.startswith(PDF_MAGIC):
        return PDF_TYPE
    if data.startswith(ZIP_MAGIC) and _is_word_document(data):
        return DOCX_TYPE
    return None


def _is_word_document(data: bytes) -> bool:
    """A DOCX is a zip, so the magic bytes alone would accept a spreadsheet, an
    archive of anything at all, or a zip containing nothing. The index has to
    name a Word document.

    Reads the central directory only — nothing is decompressed, so a zip that
    expands to a terabyte is still just its own size here, and its own size is
    already capped by `app/core/request_limits.py`.
    """
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            return DOCX_MARKER in archive.namelist()
    except (zipfile.BadZipFile, OSError):
        # A truncated or hand-made zip is not a document, and a malformed one is
        # exactly what an upload endpoint should expect to be sent.
        return False


def clean_file_name(name: str | None) -> str | None:
    """The name the HR uploaded, fit to store and to show back. `None` when
    nothing usable is left of it.

    It is never used as a path — `put()` generates the object's name for exactly
    that reason — but it arrives looking like one, and the last segment is what
    a person means by "the file". Split on both separators, because the client
    may be Windows.

    Quotes and unprintable characters go: the name ends up in a
    `Content-Disposition` header (T09.2c), where a stray `"` ends the filename
    early and a control character corrupts the header outright.
    """
    if not name:
        return None
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    kept = "".join(char for char in base if char.isprintable() and char != '"')
    return kept.strip()[:MAX_FILE_NAME_LENGTH] or None
