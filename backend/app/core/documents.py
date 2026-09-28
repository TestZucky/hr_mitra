"""What an uploaded document is allowed to be, what it is called, and what it says.

Two features take files and both take the same two types: a job description
(T09.2) and a CV (T14.1). It started in `jobs`, which was the only one that did,
and moved here the moment the second arrived, which is the rule `app/core/` is
for.

The rules at the top are security rather than bookkeeping. The type is decided
by reading the file, because the extension and the client's `Content-Type` are
typed by whoever is uploading. The name is reduced to something safe to store
and to put in a header, because it is the one piece of the upload that a person
chose.

**Reading the text out (T15.1) happens on the worker, not at the boundary**, and
everything it touches came from outside. A CV is a file a stranger made: it can
be malformed, encrypted, a zip that expands to a terabyte, or shaped to make a
parser work forever. So the extractors below are bounded on every axis that can
grow, pages, expanded bytes, characters kept, and wall-clock time, and a
document that cannot be read raises rather than returning something that looks
like an empty CV.

**Libraries chosen for their licence as much as their output.** PyMuPDF is the
fastest and best at layout, and it is AGPL, which is not a licence this product
can take on. `pdfminer.six` (MIT) and `python-docx` (MIT) are pure Python, carry
no native binaries beyond what is already here, and their layout analysis is
what puts a two-column CV in a readable order.
"""

import asyncio
import contextlib
import hashlib
import logging
import resource
import sys
import zipfile
from io import BytesIO
from pathlib import Path
from struct import error as StructError
from typing import Protocol

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from pdfminer.high_level import extract_text as pdf_text
from pdfminer.layout import LAParams
from pdfminer.pdfdocument import PDFEncryptionError
from pdfminer.psparser import PSException

logger = logging.getLogger(__name__)

PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"

PDF_TYPE = "application/pdf"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# The one entry every Word document has and no other kind of zip does.
DOCX_MARKER = "word/document.xml"

# Longer than any name a person types, and the limit most filesystems have had
# for decades. Bounded because it is stored and shown, like every other string.
MAX_FILE_NAME_LENGTH = 255


# How many pages of a PDF are read. A CV is one to three; ten is a portfolio.
# Past this it is not a CV, and reading it is work with no ceiling, which is
# the shape of every parser denial-of-service there has ever been.
MAX_PDF_PAGES = 30

# The most a DOCX may expand to once unzipped. A zip is a compression ratio
# somebody else chose: a few kilobytes can declare a gigabyte of XML, and
# `python-docx` would dutifully build a tree out of all of it. The declared
# size is read from the archive's index, so nothing is decompressed to find out.
MAX_DOCX_EXPANDED_BYTES = 40 * 1024 * 1024

# The most text kept from one document. Far more than a CV holds, and a bound
# on what goes into a database column and later into a model's context.
MAX_TEXT_CHARS = 200_000

# The most memory one PDF parse may take, as address space. A PDF's streams are
# compressed with filters the file itself names, and pdfminer expands each in
# one go with nothing to stop it: five megabytes of `/FlateDecode` applied twice
# is gigabytes, which is a worker killed by the kernel and every other HR's
# screening with it. A real CV takes a fraction of this; the interpreter and
# pdfminer alone are about 70 MB.
MAX_PDF_PARSE_MEMORY_BYTES = 512 * 1024 * 1024

# Where `python -m app.core.documents` is run from, so the child finds `app`.
_BACKEND_ROOT = Path(__file__).resolve().parents[2]

# How the child says how it ended, beyond the text on success.
_CHILD_UNREADABLE = 2
_CHILD_OUT_OF_MEMORY = 3

# How long one extraction may run before it is given up on. Generous: a
# thirty-page PDF through a pure-Python parser is seconds, not milliseconds.
EXTRACTION_TIMEOUT_SECONDS = 30.0

# Why an extraction was abandoned. For the log, never for the HR, what they
# read is written by the story that shows it (T15.2).
MALFORMED = "malformed"
ENCRYPTED = "encrypted"
TOO_LARGE_EXPANDED = "too_large_expanded"
TIMED_OUT = "timed_out"
UNSUPPORTED = "unsupported_type"


class UnreadableDocument(Exception):
    """The document could not be read at all, which is not the same as a
    document with no text in it.

    A scanned CV parses perfectly and yields nothing; a corrupt one yields
    nothing because it is corrupt. **T15.2 sends both to a human**, but only
    one of them is worth an alert, so the two are kept apart here.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


async def extract_text(data: bytes, content_type: str) -> str:
    """The text of one uploaded document. May be empty; never `None`.

    **Empty is a real answer.** A scanned CV is a picture of a CV: it parses,
    it has pages, and there is not one character in it. OCR is out of scope for
    V1 (T15), so the honest output is nothing at all and the caller decides
    what that means.

    Raises `UnreadableDocument` when the file could not be parsed, was
    encrypted, declared more expanded bytes than it may, or ran out of time.

    **A PDF is parsed in a child process** with a ceiling on its memory
    (`MAX_PDF_PARSE_MEMORY_BYTES`), because a PDF is a stack of compression
    filters its author chose, and a few megabytes can ask to become gigabytes.
    In a thread that is the whole worker gone; in a child it is one CV refused
    as `TOO_LARGE_EXPANDED`. The same child is what makes the timeout real: it
    is killed, where a thread could only be abandoned. The spawn costs a few
    hundred milliseconds against a screening of about ten seconds.

    A DOCX is read in a thread: its expansion is refused from the zip's index
    before anything is decompressed (`_refuse_a_zip_bomb`). **Its timeout
    bounds the task, not the thread**, since Python cannot interrupt running
    code; the size and expansion caps are what bound the work.
    """
    # Branched rather than looked up in a table of functions: a dict built at
    # import time holds the functions as they were *then*, which is a subtle
    # thing to debug the day one of them is wrapped or patched.
    if content_type == PDF_TYPE:
        text = await _pdf_to_text_in_a_child(data)
    elif content_type == DOCX_TYPE:
        try:
            text = await asyncio.wait_for(
                asyncio.to_thread(docx_to_text, data), EXTRACTION_TIMEOUT_SECONDS
            )
        except TimeoutError:
            raise UnreadableDocument(TIMED_OUT) from None
    else:
        # Only the two types `document_type` admits ever get this far, so this
        # is a programming error rather than a bad upload.
        raise UnreadableDocument(UNSUPPORTED)

    return text[:MAX_TEXT_CHARS]


async def _pdf_to_text_in_a_child(data: bytes) -> str:
    """`pdf_to_text` in a child process that may use only
    `MAX_PDF_PARSE_MEMORY_BYTES` and is killed at the timeout."""
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.core.documents",
        str(MAX_PDF_PARSE_MEMORY_BYTES),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        cwd=_BACKEND_ROOT,
    )
    try:
        out, _ = await asyncio.wait_for(process.communicate(data), EXTRACTION_TIMEOUT_SECONDS)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise UnreadableDocument(TIMED_OUT) from None

    if process.returncode == 0:
        return out.decode("utf-8")
    if process.returncode == _CHILD_UNREADABLE and out.decode() in (ENCRYPTED, MALFORMED):
        raise UnreadableDocument(out.decode())
    if process.returncode == _CHILD_OUT_OF_MEMORY:
        logger.warning(
            "a PDF asked for more memory than a parse may have",
            extra={"event": "documents.pdf_too_large", "limitBytes": MAX_PDF_PARSE_MEMORY_BYTES},
        )
        raise UnreadableDocument(TOO_LARGE_EXPANDED)
    # Killed by the kernel, or anything else a hostile file managed: still the
    # HR's unreadable CV, never the worker's crash.
    logger.warning(
        "a PDF parse ended abnormally",
        extra={"event": "documents.pdf_child_failed", "exitCode": process.returncode},
    )
    raise UnreadableDocument(MALFORMED)


def pdf_to_text(data: bytes) -> str:
    """A PDF's text, in the order a person would read it.

    `LAParams` is what makes that true of a two-column CV: pdfminer groups
    characters into lines and lines into boxes, then orders the boxes by how
    the text *flows* rather than by where they sit on the page. Turning that
    off (`boxes_flow=None`) sorts strictly by position and reads a two-column
    CV one line at a time straight across the gutter, measured, and it turns
    "EXPERIENCE / Backend Engineer" and "SKILLS / Python" into "EXPERIENCE,
    SKILLS, Backend Engineer, Python". Two jobs shuffled together.

    **Passed explicitly although `None` means the same thing.** pdfminer
    substitutes `LAParams()` for a missing one, so this changes no behaviour,
    it says out loud that the product depends on the flow algorithm, which is
    otherwise a default somebody could tune away without knowing what it held
    up. The defaults inside it are kept for the same reason: they are tuned
    against a large corpus, and a number picked here to make one sample CV look
    right is a number that makes the next one worse.
    """
    try:
        return pdf_text(BytesIO(data), maxpages=MAX_PDF_PAGES, laparams=LAParams())
    except PDFEncryptionError:
        # By type rather than by reading the message: a candidate sending a
        # password-protected CV is a thing that happens, and it is worth being
        # able to count separately from a file that is simply broken. Caught
        # first because pdfminer raises it from the same base as the rest.
        raise UnreadableDocument(ENCRYPTED) from None
    except PSException:
        raise UnreadableDocument(MALFORMED) from None
    except (ValueError, TypeError, AssertionError, StructError) as exc:
        # pdfminer is not exhaustive about what a malformed file raises, it
        # parses untrusted binary and lets the odd `ValueError` or a failed
        # assertion through. Left broad on purpose: **a CV that breaks the
        # parser must reach the HR as unreadable, not as a stack trace**, and
        # narrowing this to the exceptions seen so far is how the next one
        # becomes a 500 nobody expected.
        logger.info(
            "a PDF could not be parsed",
            extra={"event": "documents.pdf_unreadable", "cause": type(exc).__name__},
        )
        raise UnreadableDocument(MALFORMED) from None


def docx_to_text(data: bytes) -> str:
    """A Word document's text, paragraphs and tables in document order.

    **Not `doc.paragraphs` then `doc.tables`.** Those are two separate lists,
    so reading them in turn moves every table to the end, and a CV whose whole
    employment history is a table becomes a header followed by everything else.
    The body's own children are walked instead, which is the order the document
    was written in.
    """
    _refuse_a_zip_bomb(data)
    try:
        document = Document(BytesIO(data))
    except (KeyError, ValueError, zipfile.BadZipFile, OSError) as exc:
        # A DOCX is a zip of XML and both halves can be broken. `KeyError` is
        # what a zip missing `word/document.xml` raises from inside the library.
        logger.info(
            "a DOCX could not be parsed",
            extra={"event": "documents.docx_unreadable", "cause": type(exc).__name__},
        )
        raise UnreadableDocument(MALFORMED) from None

    body = document.element.body
    blocks: list[str] = []
    for child in body.iterchildren():
        if child.tag.endswith("}p"):
            blocks.append(Paragraph(child, document).text)
        elif child.tag.endswith("}tbl"):
            blocks.append(_table_to_text(Table(child, document)))
    return "\n".join(block for block in blocks if block.strip())


def _table_to_text(table: Table) -> str:
    """One table, a row per line and cells tab-separated.

    Tabs rather than a grid: what reads this next is a language model and a
    `<td>` border tells it nothing. What matters is that the cells of one row
    stay on one line, so "Backend Engineer | Flipkart | 2019-2024" is one fact
    rather than three.
    """
    rows = []
    for row in table.rows:
        cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
        if any(cells):
            rows.append("\t".join(cells))
    return "\n".join(rows)


def _refuse_a_zip_bomb(data: bytes) -> None:
    """Refuse an archive that declares more expanded bytes than it may.

    From the central directory, so **nothing is decompressed to find out**, the
    whole point of the check is not to do the work it is protecting against.
    A declared size can lie, and a zip whose header understates its contents
    fails later in the parser as a malformed document, which is the same answer
    by a longer road.
    """
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            expanded = sum(entry.file_size for entry in archive.infolist())
    except (zipfile.BadZipFile, OSError):
        raise UnreadableDocument(MALFORMED) from None

    if expanded > MAX_DOCX_EXPANDED_BYTES:
        logger.warning(
            "a DOCX declared more expanded bytes than it may",
            extra={"event": "documents.docx_too_large", "expandedBytes": expanded},
        )
        raise UnreadableDocument(TOO_LARGE_EXPANDED)


class IncomingFile(Protocol):
    """One file of a request, before anything has been read from it.

    Narrower than Starlette's `UploadFile`, which satisfies it: a service is not
    allowed to know about HTTP, and a bulk upload has to read its files **one at
    a time** rather than be handed a hundred `bytes`, the request may carry
    fifty megabytes, and Starlette has already spooled most of that to disk.
    Taking the file rather than its content is what keeps only one of them in
    memory at once.
    """

    # What the client called it. `None` when the part carried no filename.
    filename: str | None

    async def read(self) -> bytes: ...


def content_hash(data: bytes) -> str:
    """SHA-256 of the bytes, hex, what `applications.cv_content_hash` holds.

    Of the bytes rather than of any text extracted from them, so the same file
    sent twice is recognised before anything has been parsed. Not a security
    boundary: it answers "have I seen this exact file?", and an attacker with
    something to gain from a collision would be colliding with their own upload.
    """
    return hashlib.sha256(data).hexdigest()


def document_type(data: bytes) -> str | None:
    """What `data` actually is, or `None` if it is neither of the two allowed.

    **From the content, never the extension or the client's `Content-Type`.**
    Both of those are typed by whoever is uploading: a `.pdf` that is really an
    HTML page would otherwise be stored as a PDF and handed back with a type
    that makes a browser render it, in a signed URL on Google's domain, which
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

    Reads the central directory only, nothing is decompressed, so a zip that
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

    It is never used as a path, `put()` generates the object's name for exactly
    that reason, but it arrives looking like one, and the last segment is what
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


def _parse_a_pdf_from_stdin() -> None:
    """The child `_pdf_to_text_in_a_child` starts: the PDF on stdin, its text on
    stdout, how it ended in the exit code.

    The ceiling is set before the file is read, so nothing the file asks for is
    allocated under a looser one. **Linux enforces `RLIMIT_AS`; macOS does
    not**, so on a laptop this parses unbounded, and the containers, where it
    matters, are Linux.
    """
    limit = int(sys.argv[1])
    with contextlib.suppress(ValueError, OSError):
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    data = sys.stdin.buffer.read()
    try:
        text = pdf_to_text(data)
    except UnreadableDocument as exc:
        sys.stdout.write(exc.reason)
        sys.exit(_CHILD_UNREADABLE)
    except MemoryError:
        sys.exit(_CHILD_OUT_OF_MEMORY)
    sys.stdout.buffer.write(text[:MAX_TEXT_CHARS].encode("utf-8", "replace"))


if __name__ == "__main__":
    _parse_a_pdf_from_stdin()
