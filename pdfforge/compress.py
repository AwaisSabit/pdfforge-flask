"""Compression and repair.

Compression honesty: PDFForge compresses content streams and removes
duplicate objects. That shrinks some PDFs a lot (uncompressed text,
repeated objects) and others barely at all (already-optimised files,
scanned images - image data is not recompressed). Real before/after
sizes are always reported.
"""

from __future__ import annotations

from pypdf import PdfWriter

from .core import PdfForgeError, human_size, open_reader, writer_to_bytes


def compress_pdf(data: bytes, filename: str = "file",
                 password: str | None = None) -> tuple[bytes, dict]:
    reader = open_reader(data, filename, password)
    writer = PdfWriter()
    for page in reader.pages:
        added = writer.add_page(page)
        added.compress_content_streams()
    try:
        writer.compress_identical_objects(
            remove_duplicates=True, remove_unreferenced=True)
    except Exception:
        pass
    output = writer_to_bytes(writer)
    # Never hand back a bigger file pretending it is "compressed".
    if len(output) >= len(data):
        output = data
        note = ("This PDF was already well compressed, so the original "
                "file is returned unchanged.")
    else:
        note = "Content streams compressed and duplicate objects removed."
    saved = len(data) - len(output)
    report = {
        "original_bytes": len(data),
        "compressed_bytes": len(output),
        "original_size": human_size(len(data)),
        "compressed_size": human_size(len(output)),
        "saved_bytes": saved,
        "saved_percent": round(100 * saved / len(data), 1) if data else 0,
        "note": note,
    }
    return output, report


def repair_pdf(data: bytes, filename: str = "file") -> tuple[bytes, dict]:
    """Attempt recovery of a damaged PDF by lenient parsing and a clean
    rewrite (PyMuPDF first, then pypdf). Reports what was recovered;
    fails honestly when nothing usable can be read."""
    if not data:
        raise PdfForgeError("That file is empty.")
    errors = []

    # Attempt 1: PyMuPDF rebuilds broken cross-reference tables.
    try:
        import pymupdf

        doc = pymupdf.open(stream=data, filetype="pdf")
        if doc.needs_pass:
            raise PdfForgeError(
                "This PDF is password protected. Unlock it first, "
                "then repair if still needed.")
        page_count = doc.page_count
        if page_count == 0:
            raise ValueError("no pages recovered")
        output = doc.tobytes(garbage=4, deflate=True)
        doc.close()
        # Verify the rewritten file really opens and keeps its pages.
        reader = open_reader(output, filename)
        recovered = len(reader.pages)
        return output, {
            "method": "Rebuilt with a lenient parser and rewritten cleanly.",
            "pages_recovered": recovered,
            "original_size": human_size(len(data)),
            "repaired_size": human_size(len(output)),
        }
    except PdfForgeError:
        raise
    except Exception as exc:  # noqa: BLE001 - report, then try pypdf
        errors.append(str(exc))

    # Attempt 2: pypdf non-strict rewrite.
    try:
        reader = open_reader(data, filename)
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        output = writer_to_bytes(writer)
        return output, {
            "method": "Rewritten page by page with a lenient parser.",
            "pages_recovered": len(reader.pages),
            "original_size": human_size(len(data)),
            "repaired_size": human_size(len(output)),
        }
    except PdfForgeError:
        raise PdfForgeError(
            "This PDF could not be repaired. It may be too badly damaged, "
            "or it may not be a PDF at all. Ask the sender for a fresh copy."
        ) from None
