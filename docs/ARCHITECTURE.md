# How PDFForge is built

PDFForge is three layers over one operations library, so the browser UI,
the REST API, the CLI and the tests all exercise the same code.

## Operations library (`pdfforge/`)

Every operation takes raw bytes in and returns bytes (or a small report
dict) out, raising `PdfForgeError` with a plain-English message for
anything the user can fix.

| Module | Responsibility |
| --- | --- |
| `core.py` | Validation, friendly errors, PDF info, page-range parsing |
| `merge_split.py` | Merge, extract ranges, split every N / each / by ranges, zips |
| `transform.py` | Rotate, delete, crop, resize pages |
| `overlay.py` | Watermark (text and image), page numbers, header/footer, signature stamp |
| `metadata.py` | Metadata editing, bookmarks view/add/split-by |
| `security.py` | AES-256 protect and unlock |
| `extract.py` | Text and image extraction, search, two-PDF compare |
| `compress.py` | Stream compression with honest reporting, repair |
| `forms.py` | AcroForm detection, filling, flattening |
| `images.py` | Images to PDF, PDF pages rendered to images |
| `advanced.py` | Insert/reverse pages, metadata scrub, highlight, flatten, attachments, 2-up, form fields, sticky notes |
| `sample.py` | Generated sample document and sample form |
| `app.py` | Flask routes, upload safety, batch mode, REST API, session jobs |
| `cli.py` | Small command-line interface |

## Which library does what

- **pypdf** does most structural work: merging, splitting, rotating,
  metadata, bookmarks, encryption, extraction. Pages are attached to
  the writer before their content streams are merged or compressed,
  which pypdf 7 requires.
- **reportlab** draws overlays (watermark, page numbers, header/footer,
  signature) and generates the sample PDFs.
- **PyMuPDF (MuPDF)** renders pages to images at real DPI, highlights
  search results, bakes form fields/annotations when flattening, adds
  form fields and sticky notes, and rebuilds damaged files during
  repair. PyMuPDF is AGPL-licensed - see the README licence note.
- **Pillow** validates uploaded images and bakes watermark opacity.
- **cryptography** backs pypdf's AES-256 encryption.

## Web layer

Flask with plain HTML/CSS/JS templates - no build step. Uploads are
size-limited, content-validated (the `%PDF-` header, not just the
extension), filename-sanitised, written through a dedicated temp folder
and deleted after each job. Two-step tools (forms, metadata, bookmarks)
stash the upload under a random token, deleted on completion and swept
after an hour. Recent jobs live in the session cookie (tool, filename,
sizes in/out). Dark mode follows the system preference first, then the
user's toggle, saved in `localStorage`.

The REST API (`/api/info`, `/api/merge`, `/api/split`, `/api/rotate`,
`/api/compress`, `/api/extract-text`) accepts the same multipart uploads
and returns files or JSON; errors are JSON with HTTP 400.

## Tests

The pytest suite generates real PDFs with reportlab and asserts on real
outputs: page counts and order, rotation values, extracted text,
rendered image dimensions at a given DPI, filled form values read back,
bookmarks in the output outline, encryption actually requiring the
password, batch zip contents and report, API responses via the test
client, and error paths (wrong type, corrupt file, wrong password).
