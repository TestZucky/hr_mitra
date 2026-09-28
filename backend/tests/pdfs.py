"""Minimal PDFs, built by hand, for the extraction tests.

**No PDF-writing library, on purpose.** A generator would be a dependency added
to prove something about a parser, and, worse, it would decide the layout for
us. What the multi-column test is actually about is *where on the page* each
run of text sits, and the only way to be sure of that is to write the
coordinates. That is what `text_at` takes.

The files are deliberately small and plain: one font, no compression, no
cross-reference stream. Enough for pdfminer to read, and short enough that a
failing test can be debugged by printing the bytes.
"""

# PDF's default user space is 72 units to the inch, so this is A4-ish in points.
PAGE_WIDTH = 595
PAGE_HEIGHT = 842


def text_at(runs: list[tuple[int, int, str]]) -> str:
    """A content stream drawing each `(x, y, text)`.

    `y` counts **up from the bottom of the page**, which is PDF's own
    convention and the opposite of every screen coordinate system. A test that
    wants the top of the page asks for a large `y`.
    """
    parts = ["BT", "/F1 11 Tf"]
    for x, y, line in runs:
        parts.append(f"1 0 0 1 {x} {y} Tm")
        parts.append(f"({_escaped(line)}) Tj")
    parts.append("ET")
    return "\n".join(parts)


def _escaped(text: str) -> str:
    """`(`, `)` and `\\` end or escape a PDF string literal."""
    for character, replacement in (("\\", "\\\\"), ("(", "\\("), (")", "\\)")):
        text = text.replace(character, replacement)
    return text


def pdf(pages: list[str | bytes], *, filters: str = "") -> bytes:
    """A PDF of one content stream per page.

    `filters` is written into every stream's dictionary as it stands, for a
    test that hands in streams it has already compressed, `/Filter
    [/FlateDecode /FlateDecode]`, say.

    Written out longhand, objects, then a cross-reference table of their byte
    offsets, then the trailer, because that is what the format is, and a
    helper that hid it would be a second parser to trust.
    """
    objects: list[bytes] = []

    page_ids = [4 + index * 2 for index in range(len(pages))]
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)

    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    for index, content in enumerate(pages):
        stream = content if isinstance(content, bytes) else content.encode()
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 3 0 R >> >>"
                f" /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}]"
                f" /Contents {page_ids[index] + 1} 0 R >>"
            ).encode()
        )
        objects.append(
            f"<< /Length {len(stream)} {filters} >>\nstream\n".encode() + stream + b"\nendstream"
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"

    start_xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start_xref}\n%%EOF\n"
    ).encode()
    return bytes(out)
