"""More advanced operations: insert pages, reverse order, metadata
scrubbing, search highlighting, flattening, attachments and 2-up sheets.
"""

from __future__ import annotations

from pypdf import PdfWriter, Transformation

from .core import PdfForgeError, open_reader, writer_to_bytes
from .transform import PAGE_SIZES


def insert_blank_page(data: bytes, after_page: int, count: int = 1,
                      filename: str = "file",
                      password: str | None = None) -> bytes:
    """Insert blank page(s) after *after_page* (0 means at the start)."""
    reader = open_reader(data, filename, password)
    total = len(reader.pages)
    if after_page < 0 or after_page > total:
        raise PdfForgeError(
            f"Insert position must be between 0 and {total}.")
    if count < 1 or count > 50:
        raise PdfForgeError("Insert between 1 and 50 blank pages.")
    ref = reader.pages[min(after_page, total - 1)]
    width, height = float(ref.mediabox.width), float(ref.mediabox.height)
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index == after_page:
            for _ in range(count):
                writer.add_blank_page(width=width, height=height)
        writer.add_page(page)
    if after_page == total:
        for _ in range(count):
            writer.add_blank_page(width=width, height=height)
    return writer_to_bytes(writer)


def insert_pages_from(data: bytes, other: bytes, after_page: int,
                      filename: str = "file", other_name: str = "other.pdf",
                      password: str | None = None) -> bytes:
    reader = open_reader(data, filename, password)
    other_reader = open_reader(other, other_name)
    total = len(reader.pages)
    if after_page < 0 or after_page > total:
        raise PdfForgeError(
            f"Insert position must be between 0 and {total}.")
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index == after_page:
            for other_page in other_reader.pages:
                writer.add_page(other_page)
        writer.add_page(page)
    if after_page == total:
        for other_page in other_reader.pages:
            writer.add_page(other_page)
    return writer_to_bytes(writer)


def reverse_pages(data: bytes, filename: str = "file",
                  password: str | None = None) -> bytes:
    reader = open_reader(data, filename, password)
    writer = PdfWriter()
    for page in reversed(reader.pages):
        writer.add_page(page)
    return writer_to_bytes(writer)


def scrub_metadata(data: bytes, filename: str = "file",
                   password: str | None = None) -> bytes:
    """Remove document metadata (title/author/etc.) for privacy.

    Note: this removes the document info dictionary. It does not remove
    text or images inside the pages themselves.
    """
    reader = open_reader(data, filename, password)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.add_metadata({"/Producer": "PDFForge"})
    return writer_to_bytes(writer)


def highlight_search(data: bytes, query: str, filename: str = "file",
                     password: str | None = None) -> tuple[bytes, int]:
    """Highlight every occurrence of *query*; returns (pdf, hit count)."""
    if not query or not query.strip():
        raise PdfForgeError("Enter the text to highlight.")
    open_reader(data, filename, password)  # validate + password check
    import pymupdf

    doc = pymupdf.open(stream=data, filetype="pdf")
    if doc.needs_pass and not doc.authenticate(password or ""):
        doc.close()
        raise PdfForgeError("That password is not correct for this PDF.")
    hits = 0
    for page in doc:
        for rect in page.search_for(query.strip()):
            page.add_highlight_annot(rect)
            hits += 1
    if hits == 0:
        doc.close()
        raise PdfForgeError(f'"{query.strip()}" was not found in this PDF.')
    output = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return output, hits


def flatten_pdf(data: bytes, filename: str = "file",
                password: str | None = None) -> bytes:
    """Bake form fields and annotations into the page content."""
    open_reader(data, filename, password)
    import pymupdf

    doc = pymupdf.open(stream=data, filetype="pdf")
    if doc.needs_pass and not doc.authenticate(password or ""):
        doc.close()
        raise PdfForgeError("That password is not correct for this PDF.")
    doc.bake()
    output = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return output


def list_attachments(data: bytes, filename: str = "file",
                     password: str | None = None) -> list[dict]:
    reader = open_reader(data, filename, password)
    result = []
    try:
        attachments = reader.attachments
    except Exception:
        attachments = {}
    for name, blobs in (attachments or {}).items():
        for blob in blobs:
            result.append({"name": name, "size_bytes": len(blob)})
    return result


def extract_attachments(data: bytes, filename: str = "file",
                        password: str | None = None) -> list[tuple[str, bytes]]:
    reader = open_reader(data, filename, password)
    result = []
    try:
        attachments = reader.attachments
    except Exception:
        attachments = {}
    for name, blobs in (attachments or {}).items():
        for blob in blobs:
            result.append((name, blob))
    if not result:
        raise PdfForgeError("This PDF has no embedded file attachments.")
    return result


def add_attachment(data: bytes, attachment_name: str,
                   attachment_data: bytes, filename: str = "file",
                   password: str | None = None) -> bytes:
    if not attachment_name or not attachment_data:
        raise PdfForgeError("Choose a file to attach.")
    reader = open_reader(data, filename, password)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.add_attachment(attachment_name, attachment_data)
    return writer_to_bytes(writer)


def two_up(data: bytes, filename: str = "file",
           password: str | None = None) -> bytes:
    """Place two pages side by side on each landscape A4 sheet."""
    reader = open_reader(data, filename, password)
    sheet_w, sheet_h = PAGE_SIZES["a4"][1], PAGE_SIZES["a4"][0]  # landscape
    half_w = sheet_w / 2
    writer = PdfWriter()
    pages = list(reader.pages)
    for start in range(0, len(pages), 2):
        sheet = writer.add_blank_page(width=sheet_w, height=sheet_h)
        for slot, page in enumerate(pages[start:start + 2]):
            src_w = float(page.mediabox.width)
            src_h = float(page.mediabox.height)
            scale = min(half_w / src_w, sheet_h / src_h)
            offset_x = slot * half_w + (half_w - src_w * scale) / 2
            offset_y = (sheet_h - src_h * scale) / 2
            transform = Transformation().scale(scale, scale).translate(
                offset_x, offset_y)
            sheet.merge_transformed_page(page, transform)
    return writer_to_bytes(writer)


def add_form_field(data: bytes, field_name: str, page_number: int = 1,
                   position: str = "bottom-left",
                   filename: str = "file",
                   password: str | None = None) -> bytes:
    """Add a fillable text field to a page (turn a flat PDF into a form)."""
    if not field_name or not field_name.strip():
        raise PdfForgeError("Give the new field a name.")
    reader = open_reader(data, filename, password)
    total = len(reader.pages)
    if page_number < 1 or page_number > total:
        raise PdfForgeError(
            f"Page {page_number} does not exist - this PDF has {total} pages.")
    import pymupdf

    doc = pymupdf.open(stream=data, filetype="pdf")
    if doc.needs_pass and not doc.authenticate(password or ""):
        doc.close()
        raise PdfForgeError("That password is not correct for this PDF.")
    page = doc.load_page(page_number - 1)
    width, height = page.rect.width, page.rect.height
    spots = {
        "bottom-left": (40, height - 90),
        "bottom-right": (width - 260, height - 90),
        "top-left": (40, 50),
        "top-right": (width - 260, 50),
        "center": (width / 2 - 110, height / 2 - 15),
    }
    if position not in spots:
        doc.close()
        raise PdfForgeError("Choose a valid field position.")
    x, y = spots[position]
    widget = pymupdf.Widget()
    widget.field_name = field_name.strip()
    widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    widget.rect = pymupdf.Rect(x, y, x + 220, y + 30)
    widget.text_fontsize = 12
    page.add_widget(widget)
    output = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return output


def add_sticky_note(data: bytes, note_text: str, page_number: int = 1,
                    filename: str = "file",
                    password: str | None = None) -> bytes:
    """Attach a sticky-note annotation to a page."""
    if not note_text or not note_text.strip():
        raise PdfForgeError("Enter the note text.")
    reader = open_reader(data, filename, password)
    total = len(reader.pages)
    if page_number < 1 or page_number > total:
        raise PdfForgeError(
            f"Page {page_number} does not exist - this PDF has {total} pages.")
    import pymupdf

    doc = pymupdf.open(stream=data, filetype="pdf")
    if doc.needs_pass and not doc.authenticate(password or ""):
        doc.close()
        raise PdfForgeError("That password is not correct for this PDF.")
    page = doc.load_page(page_number - 1)
    page.add_text_annot(pymupdf.Point(40, 40), note_text.strip())
    output = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return output
