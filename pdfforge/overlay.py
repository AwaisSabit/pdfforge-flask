"""Overlays drawn with reportlab and merged onto pages:
text watermark, page numbers, header/footer and signature stamps.
"""

from __future__ import annotations

import datetime
import io
import os
import tempfile

from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from .core import PdfForgeError, open_reader, parse_page_ranges, writer_to_bytes


def _overlay_page(width: float, height: float, draw) -> object:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(width, height))
    draw(c, width, height)
    c.showPage()
    c.save()
    buffer.seek(0)
    return PdfReader(buffer).pages[0]


def _apply_overlay(data, draw_for_page, filename, password, targets=None):
    """draw_for_page(page_index, total, width, height) -> draw callable."""
    reader = open_reader(data, filename, password)
    total = len(reader.pages)
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        # pypdf 7 requires the page to belong to the writer before its
        # content stream can be replaced by a merge.
        added = writer.add_page(page)
        if targets is None or index in targets:
            width = float(page.mediabox.width)
            height = float(page.mediabox.height)
            overlay = _overlay_page(
                width, height, draw_for_page(index, total, width, height))
            added.merge_page(overlay)
    return writer_to_bytes(writer)


def add_watermark(data: bytes, text: str, opacity: float = 0.25,
                  angle: float = 45, font_size: float = 60,
                  colour: str = "#888888", filename: str = "file",
                  password: str | None = None) -> bytes:
    if not text or not text.strip():
        raise PdfForgeError("Enter the watermark text.")
    if not 0.05 <= opacity <= 1.0:
        raise PdfForgeError("Watermark opacity must be between 0.05 and 1.")
    try:
        fill = HexColor(colour)
    except Exception:
        raise PdfForgeError("That colour is not valid. Use a hex colour like #888888.") from None

    def draw_for_page(index, total, width, height):
        def draw(c, w, h):
            c.saveState()
            c.translate(w / 2, h / 2)
            c.rotate(angle)
            c.setFillColor(fill)
            c.setFillAlpha(opacity)
            c.setFont("Helvetica-Bold", font_size)
            c.drawCentredString(0, -font_size / 3, text.strip())
            c.restoreState()
        return draw

    return _apply_overlay(data, draw_for_page, filename, password)


def add_page_numbers(data: bytes, position: str = "bottom-center",
                     style: str = "page-of", start_at: int = 1,
                     font_size: float = 10, filename: str = "file",
                     password: str | None = None) -> bytes:
    positions = ("bottom-center", "bottom-right", "bottom-left",
                 "top-center", "top-right", "top-left")
    if position not in positions:
        raise PdfForgeError("Choose a valid page number position.")
    if style not in ("page-of", "number", "dash"):
        raise PdfForgeError("Choose a valid page number style.")

    def label(number, total):
        if style == "page-of":
            return f"Page {number} of {total + start_at - 1}"
        if style == "dash":
            return f"- {number} -"
        return str(number)

    def draw_for_page(index, total, width, height):
        text = label(start_at + index, total)

        def draw(c, w, h):
            c.saveState()
            c.setFont("Helvetica", font_size)
            c.setFillColor(HexColor("#333333"))
            margin = 36
            y = margin if position.startswith("bottom") else h - margin
            if position.endswith("center"):
                c.drawCentredString(w / 2, y, text)
            elif position.endswith("right"):
                c.drawRightString(w - margin, y, text)
            else:
                c.drawString(margin, y, text)
            c.restoreState()
        return draw

    return _apply_overlay(data, draw_for_page, filename, password)


def add_header_footer(data: bytes, header: str = "", footer: str = "",
                      filename: str = "file",
                      password: str | None = None) -> bytes:
    """Header/footer text with {page} {pages} {date} {filename} placeholders."""
    if not header.strip() and not footer.strip():
        raise PdfForgeError("Enter header text, footer text, or both.")
    today = datetime.date.today().isoformat()

    def fill(template, index, total):
        return (template.replace("{page}", str(index + 1))
                        .replace("{pages}", str(total))
                        .replace("{date}", today)
                        .replace("{filename}", filename))

    def draw_for_page(index, total, width, height):
        header_text = fill(header, index, total)
        footer_text = fill(footer, index, total)

        def draw(c, w, h):
            c.saveState()
            c.setFont("Helvetica", 9)
            c.setFillColor(HexColor("#555555"))
            if header_text:
                c.drawCentredString(w / 2, h - 28, header_text)
            if footer_text:
                c.drawCentredString(w / 2, 28, footer_text)
            c.restoreState()
        return draw

    return _apply_overlay(data, draw_for_page, filename, password)


POSITIONS = {
    "bottom-right": (0.68, 0.06),
    "bottom-left": (0.06, 0.06),
    "bottom-center": (0.38, 0.06),
    "top-right": (0.68, 0.88),
    "top-left": (0.06, 0.88),
    "center": (0.38, 0.45),
}


def stamp_signature(data: bytes, page_number: int = 1,
                    position: str = "bottom-right", width_pt: float = 180,
                    signature_text: str | None = None,
                    signature_image: bytes | None = None,
                    filename: str = "file",
                    password: str | None = None) -> bytes:
    """Stamp a visual signature onto one page.

    This is a visual signature stamp only - it is NOT a cryptographic
    digital signature and does not prove who signed or detect tampering.
    """
    if not signature_text and not signature_image:
        raise PdfForgeError("Type a signature or upload a signature image.")
    if position not in POSITIONS:
        raise PdfForgeError("Choose a valid signature position.")
    reader = open_reader(data, filename, password)
    total = len(reader.pages)
    if page_number < 1 or page_number > total:
        raise PdfForgeError(
            f"Page {page_number} does not exist - this PDF has {total} pages.")
    if width_pt < 40 or width_pt > 500:
        raise PdfForgeError("Signature width must be between 40 and 500 points.")

    tmp_path = None
    try:
        if signature_image:
            # reportlab needs a seekable image source; use a temp file.
            fd, tmp_path = tempfile.mkstemp(suffix=".img")
            with os.fdopen(fd, "wb") as handle:
                handle.write(signature_image)
            try:
                image = ImageReader(tmp_path)
                img_w, img_h = image.getSize()
            except Exception:
                raise PdfForgeError(
                    "That signature image could not be read. "
                    "Use a PNG or JPG image.") from None
            height_pt = width_pt * (img_h / img_w) if img_w else width_pt / 3
        else:
            height_pt = width_pt / 3.2

        def draw_for_page(index, total_pages, width, height):
            def draw(c, w, h):
                x_frac, y_frac = POSITIONS[position]
                x = w * x_frac
                y = h * y_frac
                c.saveState()
                if signature_image:
                    c.drawImage(tmp_path, x, y, width=width_pt,
                                height=height_pt, mask="auto",
                                preserveAspectRatio=True)
                else:
                    # Script-style rendering with an italic serif face.
                    font_size = max(14, width_pt / 7)
                    c.setFillColor(HexColor("#1a2a6c"))
                    c.setFont("Times-Italic", font_size)
                    c.drawString(x, y + height_pt / 3, signature_text.strip())
                    c.setStrokeColor(HexColor("#1a2a6c"))
                    c.setLineWidth(0.7)
                    c.line(x, y + height_pt / 5,
                           x + width_pt * 0.9, y + height_pt / 5)
                c.restoreState()
            return draw

        return _apply_overlay(data, draw_for_page, filename, password,
                              targets={page_number - 1})
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def add_image_watermark(data: bytes, image_bytes: bytes,
                        opacity: float = 0.3, scale: float = 0.6,
                        filename: str = "file",
                        password: str | None = None) -> bytes:
    """Centre an image watermark on every page at the given opacity.

    scale is the fraction of the page width the image should span.
    """
    if not 0.05 <= opacity <= 1.0:
        raise PdfForgeError("Watermark opacity must be between 0.05 and 1.")
    if not 0.1 <= scale <= 1.0:
        raise PdfForgeError("Watermark size must be between 10% and 100% of the page width.")
    # Bake the opacity into the image alpha channel with Pillow.
    from PIL import Image

    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    except Exception:
        raise PdfForgeError(
            "That watermark image could not be read. Use a PNG or JPG.") from None
    alpha = img.getchannel("A").point(lambda value: int(value * opacity))
    img.putalpha(alpha)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    faded = buffer.getvalue()
    img_w, img_h = img.size

    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(suffix=".png")
        with os.fdopen(fd, "wb") as handle:
            handle.write(faded)

        def draw_for_page(index, total, width, height):
            def draw(c, w, h):
                draw_w = w * scale
                draw_h = draw_w * (img_h / img_w)
                c.saveState()
                c.drawImage(tmp_path, (w - draw_w) / 2, (h - draw_h) / 2,
                            width=draw_w, height=draw_h, mask="auto")
                c.restoreState()
            return draw

        return _apply_overlay(data, draw_for_page, filename, password)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
