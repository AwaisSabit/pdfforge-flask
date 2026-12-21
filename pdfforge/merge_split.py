"""Merge and split operations."""

from __future__ import annotations

import io
import zipfile

from pypdf import PdfWriter

from .core import PdfForgeError, open_reader, parse_page_ranges, writer_to_bytes


def merge_pdfs(files: list[tuple[str, bytes]],
               password: str | None = None,
               bookmark_each: bool = False) -> bytes:
    """Merge PDFs in the given order. *files* is [(filename, bytes), ...].

    With bookmark_each, a bookmark named after each file points at the
    page where that file starts.
    """
    if len(files) < 2:
        raise PdfForgeError("Choose at least two PDF files to merge.")
    writer = PdfWriter()
    for filename, data in files:
        reader = open_reader(data, filename, password)
        start_page = len(writer.pages)
        for page in reader.pages:
            writer.add_page(page)
        if bookmark_each:
            writer.add_outline_item(title=_stem(filename),
                                    page_number=start_page)
    return writer_to_bytes(writer)


def extract_pages(data: bytes, spec: str, filename: str = "file",
                  password: str | None = None) -> bytes:
    """Build one PDF containing only the pages named by *spec* (``1-3,5``)."""
    reader = open_reader(data, filename, password)
    indexes = parse_page_ranges(spec, len(reader.pages))
    writer = PdfWriter()
    for index in indexes:
        writer.add_page(reader.pages[index])
    return writer_to_bytes(writer)


def split_every_n(data: bytes, n: int, filename: str = "file",
                  password: str | None = None) -> list[tuple[str, bytes]]:
    """Split into parts of *n* pages each. Returns [(part name, bytes)]."""
    if n < 1:
        raise PdfForgeError("Pages per part must be at least 1.")
    reader = open_reader(data, filename, password)
    total = len(reader.pages)
    parts: list[tuple[str, bytes]] = []
    base = _stem(filename)
    for start in range(0, total, n):
        end = min(start + n, total)
        writer = PdfWriter()
        for index in range(start, end):
            writer.add_page(reader.pages[index])
        label = f"pages-{start + 1}-{end}" if end > start + 1 else f"page-{start + 1}"
        parts.append((f"{base}-{label}.pdf", writer_to_bytes(writer)))
    return parts


def split_each_page(data: bytes, filename: str = "file",
                    password: str | None = None) -> list[tuple[str, bytes]]:
    return split_every_n(data, 1, filename, password)


def split_by_ranges(data: bytes, spec: str, filename: str = "file",
                    password: str | None = None) -> list[tuple[str, bytes]]:
    """One output PDF per comma-separated range in *spec*."""
    reader = open_reader(data, filename, password)
    total = len(reader.pages)
    parts = []
    base = _stem(filename)
    for chunk in str(spec).split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        indexes = parse_page_ranges(chunk, total)
        writer = PdfWriter()
        for index in indexes:
            writer.add_page(reader.pages[index])
        label = chunk.replace(" ", "")
        parts.append((f"{base}-pages-{label}.pdf", writer_to_bytes(writer)))
    if not parts:
        raise PdfForgeError("Enter at least one range, for example 1-3,4-6.")
    return parts


def zip_parts(parts: list[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts:
            archive.writestr(name, data)
    return buffer.getvalue()


def _stem(filename: str) -> str:
    name = (filename or "document").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if "." in name:
        name = name.rsplit(".", 1)[0]
    return name or "document"
