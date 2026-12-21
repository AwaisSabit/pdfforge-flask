"""Metadata editing and bookmarks (outline) tools."""

from __future__ import annotations

import re

from pypdf import PdfWriter

from .core import PdfForgeError, open_reader, writer_to_bytes
from .merge_split import _stem

EDITABLE = ("title", "author", "subject", "keywords")


def edit_metadata(data: bytes, values: dict, filename: str = "file",
                  password: str | None = None) -> bytes:
    reader = open_reader(data, filename, password)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    current = reader.metadata
    merged = {}
    for key in EDITABLE:
        if key in values and values[key] is not None:
            merged["/" + key.capitalize()] = str(values[key])
        elif current is not None:
            existing = getattr(current, key, None)
            if existing:
                merged["/" + key.capitalize()] = existing
    merged["/Producer"] = "PDFForge"
    writer.add_metadata(merged)
    return writer_to_bytes(writer)


def list_bookmarks(data: bytes, filename: str = "file",
                   password: str | None = None) -> list[dict]:
    """Flatten the outline into [{title, page (1-based), level}]."""
    reader = open_reader(data, filename, password)
    result: list[dict] = []

    def walk(items, level):
        for item in items:
            if isinstance(item, list):
                walk(item, level + 1)
            else:
                try:
                    page_index = reader.get_destination_page_number(item)
                except Exception:
                    page_index = None
                result.append({
                    "title": str(getattr(item, "title", "") or "Untitled"),
                    "page": (page_index + 1) if page_index is not None else None,
                    "level": level,
                })

    try:
        walk(reader.outline, 0)
    except Exception:
        return []
    return result


def add_bookmarks(data: bytes, entries: list[tuple[str, int]],
                  filename: str = "file",
                  password: str | None = None) -> bytes:
    """Add bookmarks from [(title, 1-based page), ...], keeping existing ones."""
    if not entries:
        raise PdfForgeError("Add at least one bookmark (title and page).")
    reader = open_reader(data, filename, password)
    total = len(reader.pages)
    existing = [(b["title"], b["page"]) for b in list_bookmarks(
        data, filename, password) if b["page"]]
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    combined = existing + list(entries)
    combined.sort(key=lambda item: item[1])
    for title, page_number in combined:
        title = str(title).strip()
        if not title:
            raise PdfForgeError("Every bookmark needs a title.")
        if page_number < 1 or page_number > total:
            raise PdfForgeError(
                f'Bookmark "{title}" points at page {page_number}, '
                f"but this PDF has {total} pages.")
        writer.add_outline_item(title=title, page_number=page_number - 1)
    return writer_to_bytes(writer)


def parse_bookmark_lines(text: str) -> list[tuple[str, int]]:
    """Parse lines like ``Chapter One | 3`` or ``Chapter One, 3``."""
    entries = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        match = re.match(r"^(.*?)[|,]\s*(\d+)\s*$", line)
        if not match:
            raise PdfForgeError(
                f'Could not read bookmark line "{line}". '
                "Write one per line like: Chapter One | 3")
        entries.append((match.group(1).strip(), int(match.group(2))))
    return entries


def split_by_bookmarks(data: bytes, filename: str = "file",
                       password: str | None = None) -> list[tuple[str, bytes]]:
    """Split at each top-level bookmark into separate PDFs."""
    reader = open_reader(data, filename, password)
    total = len(reader.pages)
    marks = [b for b in list_bookmarks(data, filename, password)
             if b["level"] == 0 and b["page"]]
    if not marks:
        raise PdfForgeError(
            "This PDF has no top-level bookmarks to split by. "
            "Add bookmarks first, or split by page ranges.")
    marks.sort(key=lambda b: b["page"])
    parts = []
    base = _stem(filename)
    for i, mark in enumerate(marks):
        start = mark["page"] - 1
        end = (marks[i + 1]["page"] - 1) if i + 1 < len(marks) else total
        if end <= start:
            continue
        writer = PdfWriter()
        for index in range(start, end):
            writer.add_page(reader.pages[index])
        safe_title = re.sub(r"[^A-Za-z0-9 _-]+", "", mark["title"]).strip()
        safe_title = safe_title.replace(" ", "-") or f"part-{i + 1}"
        parts.append((f"{base}-{safe_title}.pdf", writer_to_bytes(writer)))
    if not parts:
        raise PdfForgeError("No usable bookmark sections were found.")
    return parts
