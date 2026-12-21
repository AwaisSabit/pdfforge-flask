"""Core helpers: validation, friendly errors, PDF info, page ranges.

Every operation in PDFForge works on raw bytes in and bytes out, so the
Flask layer, the REST API, the CLI and the tests all share one code path.
"""

from __future__ import annotations

import io
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError


class PdfForgeError(Exception):
    """A user-facing error with a plain-English message."""


def validate_pdf_bytes(data: bytes, filename: str = "file") -> None:
    """Check that *data* really looks like a PDF, not just by extension."""
    if not data:
        raise PdfForgeError(f"{filename} is empty.")
    # PDF header must appear near the start (spec allows some leading junk).
    if b"%PDF-" not in data[:1024]:
        raise PdfForgeError(
            f"{filename} does not look like a PDF file. "
            "Please choose a real PDF document."
        )


def open_reader(data: bytes, filename: str = "file",
                password: str | None = None) -> PdfReader:
    """Open *data* as a PdfReader, raising PdfForgeError with clear text."""
    validate_pdf_bytes(data, filename)
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
    except Exception:
        raise PdfForgeError(
            f"{filename} could not be read. It may be corrupt or damaged. "
            "Try the Repair tool."
        ) from None
    if reader.is_encrypted:
        if password:
            result = reader.decrypt(password)
            if int(result) == 0:
                raise PdfForgeError("That password is not correct for this PDF.")
        else:
            # Some PDFs are encrypted with an empty user password (only
            # permissions are restricted); those open fine.
            try:
                result = reader.decrypt("")
            except Exception:
                result = 0
            if int(result) == 0:
                raise PdfForgeError(
                    "This PDF is password protected. "
                    "Enter its password, or unlock it first with the Protect tool."
                )
    try:
        # Force parsing of the page tree so corrupt files fail here,
        # with a friendly message, instead of deep inside an operation.
        _ = len(reader.pages)
    except Exception:
        raise PdfForgeError(
            f"{filename} could not be read. It may be corrupt or damaged. "
            "Try the Repair tool."
        ) from None
    return reader


def pdf_version(data: bytes) -> str:
    match = re.search(rb"%PDF-(\d+\.\d+)", data[:1024])
    return match.group(1).decode() if match else "unknown"


def human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def pdf_info(data: bytes, filename: str = "file",
             password: str | None = None) -> dict:
    """Return a plain dict describing the PDF (used by UI, API and CLI)."""
    validate_pdf_bytes(data, filename)
    encrypted = False
    try:
        probe = PdfReader(io.BytesIO(data), strict=False)
        encrypted = bool(probe.is_encrypted)
    except Exception:
        pass
    reader = open_reader(data, filename, password)
    meta = reader.metadata
    pages = []
    for index, page in enumerate(reader.pages, start=1):
        box = page.mediabox
        width_pt = float(box.width)
        height_pt = float(box.height)
        pages.append({
            "page": index,
            "width_pt": round(width_pt, 1),
            "height_pt": round(height_pt, 1),
            "width_mm": round(width_pt * 25.4 / 72, 1),
            "height_mm": round(height_pt * 25.4 / 72, 1),
            "rotation": int(page.get("/Rotate", 0) or 0),
        })
    fields = reader.get_fields() or {}
    return {
        "filename": filename,
        "file_size_bytes": len(data),
        "file_size": human_size(len(data)),
        "pdf_version": pdf_version(data),
        "page_count": len(reader.pages),
        "encrypted": encrypted,
        "metadata": {
            "title": (meta.title if meta else None) or "",
            "author": (meta.author if meta else None) or "",
            "subject": (meta.subject if meta else None) or "",
            "keywords": (meta.keywords if meta else None) or "",
            "creator": (meta.creator if meta else None) or "",
            "producer": (meta.producer if meta else None) or "",
        },
        "pages": pages,
        "form_field_count": len(fields),
        "has_bookmarks": bool(_safe_outline(reader)),
    }


def _safe_outline(reader: PdfReader):
    try:
        return reader.outline
    except Exception:
        return []


def parse_page_ranges(spec: str, page_count: int) -> list[int]:
    """Parse ``1-3,5,8-10`` into a list of 0-based page indexes.

    Order is preserved and duplicates are removed. Raises PdfForgeError
    with a clear message for anything invalid.
    """
    if spec is None or not str(spec).strip():
        raise PdfForgeError("Enter at least one page or range, for example 1-3,5.")
    result: list[int] = []
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, _, end_s = part.partition("-")
            try:
                start, end = int(start_s), int(end_s)
            except ValueError:
                raise PdfForgeError(
                    f'"{part}" is not a valid page range. Use forms like 2-5.'
                ) from None
            if start > end:
                raise PdfForgeError(
                    f'Range "{part}" goes backwards. Write it as {end}-{start}.'
                )
            numbers = range(start, end + 1)
        else:
            try:
                numbers = [int(part)]
            except ValueError:
                raise PdfForgeError(
                    f'"{part}" is not a page number. Use forms like 3 or 2-5.'
                ) from None
        for number in numbers:
            if number < 1 or number > page_count:
                raise PdfForgeError(
                    f"Page {number} does not exist - this PDF has "
                    f"{page_count} page{'s' if page_count != 1 else ''}."
                )
            index = number - 1
            if index not in result:
                result.append(index)
    if not result:
        raise PdfForgeError("Enter at least one page or range, for example 1-3,5.")
    return result


def writer_to_bytes(writer) -> bytes:
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
