"""Sample PDFs so every tool can be tried instantly, without a file handy."""

from __future__ import annotations

import io

from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

CHAPTERS = [
    ("Chapter One - Getting Started",
     "Welcome to the PDFForge sample document. This file was generated "
     "for you so every tool can be tried straight away. Merge it, split "
     "it, rotate a page, stamp a watermark across it, or search inside "
     "it for the word banana."),
    ("Chapter Two - Working With Pages",
     "Pages can be reordered, deleted, cropped and resized. This sample "
     "has four pages and three bookmarks, so the split-by-bookmarks tool "
     "has something real to work with. The quick brown fox jumps over "
     "the lazy dog."),
    ("Chapter Three - Pictures and Text",
     "The next page carries an embedded picture, which the extract-images "
     "tool can pull back out. Text extraction reads these paragraphs "
     "because they are real text, not a scan. Remember the word banana "
     "appears twice in this document."),
]


def _sample_image() -> bytes:
    img = Image.new("RGB", (640, 400), (245, 240, 230))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 600, 360], outline=(180, 60, 40), width=6)
    draw.ellipse([220, 90, 420, 290], fill=(60, 120, 200))
    draw.rectangle([90, 300, 550, 340], fill=(240, 170, 60))
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def make_sample_pdf() -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    c.setTitle("PDFForge Sample Document")
    c.setAuthor("PDFForge")
    c.setSubject("A sample PDF for trying every PDFForge tool")
    c.setKeywords("sample, pdfforge, demo")

    for chapter_index, (title, body) in enumerate(CHAPTERS):
        c.bookmarkPage(f"chapter{chapter_index}")
        c.addOutlineEntry(title, f"chapter{chapter_index}", level=0)
        c.setFont("Helvetica-Bold", 20)
        c.drawString(20 * mm, height - 30 * mm, title)
        c.setFont("Helvetica", 12)
        text = c.beginText(20 * mm, height - 45 * mm)
        text.setLeading(17)
        for line in _wrap(body, 88):
            text.textLine(line)
        c.drawText(text)
        c.setFont("Helvetica-Oblique", 10)
        c.drawString(20 * mm, 20 * mm,
                     f"Sample page {chapter_index + 1} of 4")
        c.showPage()

    # Page 4: embedded picture.
    c.bookmarkPage("picture")
    c.addOutlineEntry("Chapter Four - The Picture Page", "picture", level=0)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(20 * mm, height - 30 * mm, "Chapter Four - The Picture Page")
    from reportlab.lib.utils import ImageReader
    c.drawImage(ImageReader(io.BytesIO(_sample_image())),
                20 * mm, height - 150 * mm, width=160 * mm, height=100 * mm)
    c.setFont("Helvetica", 12)
    c.drawString(20 * mm, height - 165 * mm,
                 "This page carries an embedded PNG picture.")
    c.setFont("Helvetica-Oblique", 10)
    c.drawString(20 * mm, 20 * mm, "Sample page 4 of 4")
    c.showPage()
    c.save()
    return buffer.getvalue()


def make_sample_form() -> bytes:
    """A small fillable AcroForm for trying the Fill Forms tool."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    c.setTitle("PDFForge Sample Form")
    c.setFont("Helvetica-Bold", 18)
    c.drawString(20 * mm, height - 30 * mm, "Sample Application Form")
    c.setFont("Helvetica", 12)
    form = c.acroForm

    y = height - 55 * mm
    for label, field in (("Full name", "full_name"),
                         ("Email address", "email"),
                         ("City", "city")):
        c.drawString(20 * mm, y + 2 * mm, label)
        form.textfield(name=field, x=60 * mm, y=y, width=110 * mm,
                       height=8 * mm, borderWidth=1)
        y -= 18 * mm

    c.drawString(20 * mm, y + 2 * mm, "Course")
    form.choice(name="course", x=60 * mm, y=y, width=110 * mm, height=8 * mm,
                options=["Python Basics", "Web Development", "Data Analysis"],
                borderWidth=1)
    y -= 18 * mm
    c.drawString(20 * mm, y + 2 * mm, "Subscribe to newsletter")
    form.checkbox(name="subscribe", x=75 * mm, y=y, size=6 * mm, borderWidth=1)
    c.showPage()
    c.save()
    return buffer.getvalue()


def _wrap(text: str, width: int) -> list[str]:
    words = text.split()
    lines, current = [], ""
    for word in words:
        if len(current) + len(word) + 1 > width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    return lines
