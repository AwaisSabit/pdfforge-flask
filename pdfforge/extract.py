"""Text and image extraction, in-PDF search, and two-PDF comparison."""

from __future__ import annotations

import difflib
import io
import re

from .core import PdfForgeError, open_reader
from .merge_split import _stem


def extract_text(data: bytes, filename: str = "file",
                 password: str | None = None) -> list[dict]:
    """Per-page text. Scanned/image-only pages return empty text - there is
    no OCR in PDFForge, and the UI says so plainly."""
    reader = open_reader(data, filename, password)
    pages = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        pages.append({"page": index, "text": text.strip()})
    return pages


def extract_text_file(data: bytes, filename: str = "file",
                      password: str | None = None) -> bytes:
    pages = extract_text(data, filename, password)
    chunks = []
    for entry in pages:
        chunks.append(f"----- Page {entry['page']} -----\n{entry['text']}\n")
    return "\n".join(chunks).encode("utf-8")


def extract_images(data: bytes, filename: str = "file",
                   password: str | None = None) -> list[tuple[str, bytes]]:
    """Pull embedded raster images out as [(name, bytes), ...]."""
    reader = open_reader(data, filename, password)
    found: list[tuple[str, bytes]] = []
    base = _stem(filename)
    for page_index, page in enumerate(reader.pages, start=1):
        try:
            images = list(page.images)
        except Exception:
            images = []
        for image_index, image in enumerate(images, start=1):
            try:
                raw = image.data
            except Exception:
                continue
            if not raw:
                continue
            name = getattr(image, "name", "") or f"image-{image_index}"
            ext = _image_extension(raw, name)
            found.append((
                f"{base}-page{page_index}-image{image_index}{ext}", raw))
    if not found:
        raise PdfForgeError(
            "No embedded images were found in this PDF. "
            "Vector drawings and scanned pages rendered as one big image "
            "may not extract as separate pictures.")
    return found


def _image_extension(raw: bytes, name: str) -> str:
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if raw[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if "." in name:
        suffix = "." + name.rsplit(".", 1)[-1].lower()
        if suffix in (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff", ".jp2"):
            return suffix
    return ".bin"


def search_pdf(data: bytes, query: str, filename: str = "file",
               password: str | None = None,
               context_chars: int = 60) -> dict:
    if not query or not query.strip():
        raise PdfForgeError("Enter the text to search for.")
    needle = query.strip()
    pages = extract_text(data, filename, password)
    pattern = re.compile(re.escape(needle), re.IGNORECASE)
    matches = []
    total_hits = 0
    for entry in pages:
        text = entry["text"]
        hits = list(pattern.finditer(text))
        if not hits:
            continue
        total_hits += len(hits)
        snippets = []
        for hit in hits[:5]:
            start = max(0, hit.start() - context_chars)
            end = min(len(text), hit.end() + context_chars)
            snippet = text[start:end].replace("\n", " ").strip()
            if start > 0:
                snippet = "..." + snippet
            if end < len(text):
                snippet = snippet + "..."
            snippets.append(snippet)
        matches.append({"page": entry["page"], "count": len(hits),
                        "snippets": snippets})
    return {"query": needle, "total_hits": total_hits,
            "pages_with_hits": len(matches), "matches": matches}


def compare_pdfs(data_a: bytes, data_b: bytes,
                 name_a: str = "first.pdf", name_b: str = "second.pdf") -> dict:
    """Page counts, metadata differences and a per-page text diff summary."""
    from .core import pdf_info

    info_a = pdf_info(data_a, name_a)
    info_b = pdf_info(data_b, name_b)
    meta_diff = {}
    for key in ("title", "author", "subject", "keywords", "creator", "producer"):
        if info_a["metadata"][key] != info_b["metadata"][key]:
            meta_diff[key] = {"first": info_a["metadata"][key],
                              "second": info_b["metadata"][key]}
    text_a = extract_text(data_a, name_a)
    text_b = extract_text(data_b, name_b)
    page_diffs = []
    total_added = total_removed = 0
    for i in range(max(len(text_a), len(text_b))):
        lines_a = text_a[i]["text"].splitlines() if i < len(text_a) else []
        lines_b = text_b[i]["text"].splitlines() if i < len(text_b) else []
        added, removed, samples = [], [], []
        for line in difflib.unified_diff(lines_a, lines_b, lineterm=""):
            if line.startswith("+") and not line.startswith("+++"):
                added.append(line[1:])
            elif line.startswith("-") and not line.startswith("---"):
                removed.append(line[1:])
        total_added += len(added)
        total_removed += len(removed)
        for line in removed[:3]:
            samples.append({"type": "removed", "text": line})
        for line in added[:3]:
            samples.append({"type": "added", "text": line})
        page_diffs.append({
            "page": i + 1,
            "added_lines": len(added),
            "removed_lines": len(removed),
            "identical": not added and not removed,
            "samples": samples,
        })
    return {
        "first": {"filename": name_a, "page_count": info_a["page_count"],
                  "file_size": info_a["file_size"]},
        "second": {"filename": name_b, "page_count": info_b["page_count"],
                   "file_size": info_b["file_size"]},
        "metadata_differences": meta_diff,
        "total_added_lines": total_added,
        "total_removed_lines": total_removed,
        "pages": page_diffs,
    }
