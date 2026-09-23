"""Render the plain-text sources in src/ into PDF and DOCX test documents."""

import sys
from pathlib import Path

from docx import Document
from docx.shared import Pt
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

SRC = Path(__file__).parent

styles = getSampleStyleSheet()
TITLE = ParagraphStyle("t", parent=styles["Title"], fontSize=18, spaceAfter=2, alignment=TA_LEFT)
CONTACT = ParagraphStyle("c", parent=styles["Normal"], fontSize=9.5, textColor="#444444", spaceAfter=2)
H2 = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=3)
H3 = ParagraphStyle("h3", parent=styles["Heading3"], fontSize=10.5, spaceBefore=6, spaceAfter=2)
BODY = ParagraphStyle("b", parent=styles["Normal"], fontSize=9.5, leading=13, spaceAfter=3)
BULLET = ParagraphStyle("bu", parent=BODY, spaceAfter=1)


def parse(text):
    """Yield (kind, content) for each line of the simple markup."""
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            yield ("blank", "")
        elif line.startswith("### "):
            yield ("h3", line[4:])
        elif line.startswith("## "):
            yield ("h2", line[3:])
        elif line.startswith("# "):
            yield ("h1", line[2:])
        elif line.startswith("- "):
            yield ("bullet", line[2:])
        else:
            yield ("body", line)


def to_pdf(text, out):
    doc = SimpleDocTemplate(
        str(out), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=out.stem,
    )
    flow, bullets, first_body_is_contact = [], [], False
    for kind, content in parse(text):
        if kind != "bullet" and bullets:
            flow.append(ListFlowable(
                [ListItem(Paragraph(b, BULLET), leftIndent=10) for b in bullets],
                bulletType="bullet", bulletFontSize=6, leftIndent=10, spaceAfter=3,
            ))
            bullets = []
        if kind == "h1":
            flow.append(Paragraph(content, TITLE))
            first_body_is_contact = True
        elif kind == "h2":
            flow.append(Paragraph(content.upper(), H2))
            first_body_is_contact = False
        elif kind == "h3":
            flow.append(Paragraph(f"<b>{content}</b>", H3))
        elif kind == "bullet":
            bullets.append(content)
        elif kind == "body":
            flow.append(Paragraph(content, CONTACT if first_body_is_contact else BODY))
        elif kind == "blank":
            flow.append(Spacer(1, 3))
    if bullets:
        flow.append(ListFlowable(
            [ListItem(Paragraph(b, BULLET), leftIndent=10) for b in bullets],
            bulletType="bullet", bulletFontSize=6, leftIndent=10,
        ))
    doc.build(flow)


def to_docx(text, out):
    d = Document()
    normal = d.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)
    for kind, content in parse(text):
        if kind == "h1":
            d.add_heading(content, level=0)
        elif kind == "h2":
            d.add_heading(content, level=1)
        elif kind == "h3":
            d.add_heading(content, level=2)
        elif kind == "bullet":
            d.add_paragraph(content, style="List Bullet")
        elif kind == "body":
            d.add_paragraph(content)
    d.save(str(out))


def main(pairs):
    for name, fmt, dest in pairs:
        text = (SRC / f"{name}.txt").read_text()
        out = Path(dest)
        out.parent.mkdir(parents=True, exist_ok=True)
        (to_pdf if fmt == "pdf" else to_docx)(text, out)
        print(f"{out}  ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    # argv: name:fmt:dest triples
    main([tuple(a.split("::")) for a in sys.argv[1:]])
