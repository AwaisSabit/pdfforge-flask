"""Images to PDF, and PDF pages rendered to images.

Page rendering uses PyMuPDF (MuPDF), which is licensed under the AGPL -
see the README licence note. Rendering is real rasterisation at the
requested DPI, never a fake preview.
"""

from __future__ import annotations

import io

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from .core import PdfForgeError, open_reader, parse_page_ranges
from .merge_split import _stem
from .transform import PAGE_SIZES


def images_to_pdf(images: list[tuple[str, bytes]],
                  page_size: str = "fit") -> bytes:
    """One image per page, in the given order.

    page_size "fit" makes each page exactly the image size;
    "a4"/"letter" centre the image on that page size, scaled to fit.
    """
    if not images:
        raise PdfForgeError("Choose at least one image.")
    if page_size not in ("fit", "a4", "letter"):
        raise PdfForgeError("Page size must be fit, A4 or Letter.")
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer)
    for filename, data in images:
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
            with Image.open(io.BytesIO(data)) as img:
                width_px, height_px = img.size
                mode = img.mode
        except Exception:
            raise PdfForgeError(
                f"{filename} could not be read as an image. "
                "Use JPG or PNG files.") from None
        if width_px < 1 or height_px < 1:
            raise PdfForgeError(f"{filename} appears to be an empty image.")
        if page_size == "fit":
            page_w, page_h = float(width_px), float(height_px)
            draw_x = draw_y = 0.0
            draw_w, draw_h = page_w, page_h
        else:
            page_w, page_h = PAGE_SIZES[page_size]
            margin = 36
            scale = min((page_w - 2 * margin) / width_px,
                        (page_h - 2 * margin) / height_px)
            draw_w, draw_h = width_px * scale, height_px * scale
            draw_x = (page_w - draw_w) / 2
            draw_y = (page_h - draw_h) / 2
        c.setPageSize((page_w, page_h))
        c.drawImage(ImageReader(io.BytesIO(data)), draw_x, draw_y,
                    width=draw_w, height=draw_h, mask="auto")
        c.showPage()
    c.save()
    return buffer.getvalue()


def pdf_pages_to_images(data: bytes, dpi: int = 150, fmt: str = "png",
                        spec: str | None = None,
                        filename: str = "file",
                        password: str | None = None) -> list[tuple[str, bytes]]:
    """Render pages to PNG/JPG at the requested DPI via PyMuPDF."""
    if fmt not in ("png", "jpg"):
        raise PdfForgeError("Image format must be PNG or JPG.")
    if dpi < 36 or dpi > 600:
        raise PdfForgeError("DPI must be between 36 and 600.")
    reader = open_reader(data, filename, password)
    total = len(reader.pages)
    if spec and str(spec).strip():
        indexes = parse_page_ranges(spec, total)
    else:
        indexes = list(range(total))

    import pymupdf

    doc = pymupdf.open(stream=data, filetype="pdf")
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            doc.close()
            raise PdfForgeError("That password is not correct for this PDF.")
    zoom = dpi / 72.0
    matrix = pymupdf.Matrix(zoom, zoom)
    base = _stem(filename)
    results = []
    try:
        for index in indexes:
            page = doc.load_page(index)
            pixmap = page.get_pixmap(matrix=matrix, alpha=False)
            if fmt == "png":
                raw = pixmap.tobytes("png")
            else:
                raw = pixmap.tobytes("jpeg")
            results.append((f"{base}-page{index + 1}.{fmt}", raw))
    finally:
        doc.close()
    return results
