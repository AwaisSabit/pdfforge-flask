# Changelog

## 1.0.0 - 21 December 2026

First release of PDFForge, an advanced PDF toolkit with a Flask web UI.

- 33 browser tools: merge, split, rotate, delete, insert and reverse
  pages, bookmarks, 2-up sheets, crop, resize, text and image
  watermarks, page numbers, header/footer placeholders, visual
  signature stamp, form detection/filling/flattening, add form field,
  sticky notes, metadata view/edit/remove, AES-256 protect and unlock,
  text and image extraction, images to PDF, PDF pages to images at
  selectable DPI, attachments, compression with honest reporting,
  repair, PDF info with page previews, in-PDF search, search
  highlighting, two-PDF comparison, and batch mode with a per-file
  report.
- REST API for info, merge, split, rotate, compress and extract-text,
  with a docs page and curl examples.
- Small CLI over the same operations library.
- Dark mode, recent-jobs list, drag-and-drop uploads with reordering,
  sample PDF and sample form downloads.
- Upload safety: size limit, content validation, sanitised filenames,
  temporary storage deleted after each job.
- Honest limitations documented: no OCR, visual-only signatures, no
  true redaction or PDF/A conversion, variable compression gains,
  best-effort repair.
