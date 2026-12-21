# PDFForge

A friendly, advanced PDF toolkit that runs in your browser on your own
computer. Upload a PDF, do the job, download the result - no account, and
uploads are deleted after each job.

Built as part of a 30-day portfolio challenge, Nov–Dec 2026.

## Tools

**Organise** - Merge (with reordering and optional per-file bookmarks),
Split (ranges, every N pages, each page, one file per range), Rotate,
Delete pages, Insert pages (blank or from another PDF), Reverse page
order, Bookmarks (view, add, split by bookmarks), 2 pages per sheet.

**Edit** - Crop, Resize (A4/Letter/A5/Legal), Watermark (text or image,
with opacity/angle/size/colour), Page numbers, Header and footer with
`{page}` `{pages}` `{date}` `{filename}` placeholders, Sign PDF (visual
signature stamp), Fill forms (detect fields, fill, optional flatten),
Add form field, Add sticky note, Flatten, Metadata view/edit.

**Secure** - Protect with AES-256 password encryption (user and owner
passwords), unlock with the password, remove metadata for privacy.

**Extract and convert** - Extract text (in browser or `.txt`), extract
embedded images, images to PDF, PDF pages to PNG/JPG at selectable DPI,
list/extract/add file attachments.

**Optimise and inspect** - Compress with honest before/after sizes,
repair damaged PDFs, PDF info with page preview thumbnails, search
inside a PDF, highlight search results, compare two PDFs (page counts,
metadata differences, per-page text diff).

**Power tools** - Batch mode (one operation over many PDFs, zip plus a
per-file success/failure report), a REST API with a docs page and curl
examples, a small CLI, dark mode, recent-jobs list, and one-click sample
PDFs so every tool can be tried instantly.

## Run it

Windows (PowerShell or Command Prompt):

```bat
cd pdfforge-flask
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

macOS / Linux:

```bash
cd pdfforge-flask
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Then open http://127.0.0.1:5000/ in your browser. `python -m pdfforge`
also works. A small CLI is included: `pdfforge --help`.

## How it works

One operations library (`pdfforge/`) sits under the Flask UI, the REST
API and the CLI, so all three share the same tested code. pypdf handles
document structure, reportlab draws overlays and samples, PyMuPDF
renders pages and repairs damaged files, Pillow handles images, and
cryptography backs AES-256 encryption. See `docs/USAGE.md` for a tool by
tool guide and `docs/ARCHITECTURE.md` for the design.

Upload safety: 32 MB request limit, PDF content validation (not just
the file extension), sanitised filenames, uploads written to a
temporary folder and deleted after each job. Two-step tools hold the
upload under a random token until the job finishes. There is no
authentication - PDFForge is a local tool, so do not expose it to the
internet without your own access control in front of it.

## Limitations - stated plainly

- **No OCR.** Scanned or image-only PDFs have no text layer, so text
  extraction and search return nothing for those pages. PDFForge says
  so instead of pretending.
- **Signatures are visual stamps**, not cryptographic digital
  signatures. They do not prove who signed or detect tampering.
- **No true redaction and no PDF/A conversion.** Cropping and metadata
  removal hide or strip document info; they do not erase content inside
  pages. Do not rely on them to remove sensitive text.
- **Compression gains vary.** Content streams are compressed and
  duplicate objects removed; already-optimised files and scanned images
  shrink little, and image data is not recompressed. Real before/after
  sizes are always shown, and the original is returned unchanged rather
  than a bigger "compressed" file.
- **Repair is best effort.** Broken cross-reference tables and similar
  damage usually recover; badly truncated files may not, and the tool
  says so honestly.
- Encrypted PDFs need their password for most tools.
- The animated UI was verified through the HTTP layer and the test
  suite; a visual check in a real browser is still worth doing on your
  own machine after first run.

## Tests

```bash
python -m pytest
```

The suite generates real PDFs and asserts on real outputs: merge order
and page counts, split ranges, rotation values, watermark and page
number text, metadata round-trips, encryption requiring the password,
form values read back after filling and flattening, rendered image
dimensions at a given DPI, bookmarks in the output outline, batch zip
contents, API responses, and error handling for wrong file types,
corrupt PDFs and wrong passwords.

## Licence

PDFForge itself is MIT licensed (see `LICENSE`). It depends on
[PyMuPDF](https://pymupdf.readthedocs.io/) for page rendering,
highlighting, flattening and repair; PyMuPDF is licensed under the
**AGPL**, so if you distribute PDFForge bundled with PyMuPDF or offer it
as a network service, the AGPL terms apply to that combination. The
other dependencies (Flask, pypdf, reportlab, Pillow, cryptography) are
permissively licensed.
