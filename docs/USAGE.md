# PDFForge usage guide

PDFForge is a PDF toolkit that runs in your browser on your own computer.
This guide walks through the main jobs. If you have no PDF handy, download
the **sample PDF** and **sample form** from the home page first - every
tool below can be tried on them.

## Organise pages

- **Merge PDFs** - choose two or more files, reorder them with the Up/Down
  buttons, optionally add a bookmark per file, download one PDF.
- **Split PDF** - extract ranges like `1-3,5,8-10` into one PDF, make one
  PDF per range (zip), split every N pages, or every page separate.
- **Rotate / Delete / Insert / Reverse** - page numbers are 1-based and
  ranges work everywhere a page list is asked for (`2,4-6`).
- **Bookmarks** - upload to see the outline, add bookmarks one per line as
  `Chapter One | 3`, or split the document at its top-level bookmarks.
- **2 Pages per Sheet** - side-by-side landscape sheets for printing.

## Edit pages

- **Crop** amounts are in points (72 pt = 1 inch). Cropping hides the
  trimmed area; it does not erase the hidden content from the file.
- **Resize** to A4/Letter/A5/Legal, fitted proportionally or stretched.
- **Watermark** - text with opacity, angle, size and colour, or an image.
- **Page numbers** and **header/footer** with `{page}`, `{pages}`,
  `{date}` and `{filename}` placeholders.
- **Sign PDF** stamps a typed or uploaded signature image. It is a visual
  stamp only, not a cryptographic digital signature.
- **Fill Forms** detects AcroForm fields and lets you fill them; tick
  *Flatten* to bake the values into the page. **Add Form Field** makes a
  flat PDF fillable; **Add Sticky Note** attaches a note annotation.
- **Flatten PDF** bakes fields and annotations into the page content.
- **Metadata** views and edits title/author/subject/keywords;
  **Remove Metadata** strips document info for privacy.

## Secure

- **Protect PDF** encrypts with AES-256 (user password to open, optional
  owner password for permissions) or unlocks with the current password.
- Most other tools accept the PDF password if the file is protected.

## Extract and convert

- **Extract Text** shows per-page text or downloads a `.txt`. Scanned
  pages have no text layer and PDFForge has no OCR - it says so plainly.
- **Extract Images** pulls embedded pictures out (zip when several).
- **Images to PDF** orders JPG/PNG files onto fit/A4/Letter pages.
- **PDF to Images** renders real pages at your chosen DPI (36-600) as
  PNG or JPG, all pages or a range.
- **Attachments** lists, extracts or adds embedded files.

## Optimise and inspect

- **Compress** reports real before/after sizes. Already-optimised files
  and scanned images shrink little; the original is returned unchanged
  rather than a bigger "compressed" file.
- **Repair** tries a lenient parse and clean rewrite, and reports how
  many pages were recovered - or fails honestly.
- **PDF Info** shows pages, sizes, metadata, encryption, bookmarks and
  page preview thumbnails.
- **Search in PDF** finds text with context snippets;
  **Highlight Search** downloads a copy with every hit highlighted.
- **Compare PDFs** shows page counts, metadata differences and a
  per-page text diff, downloadable as a report.

## Power tools

- **Batch Mode** runs compress, rotate, watermark, protect or text
  extraction over many PDFs and returns a zip with a per-file
  success/failure report.
- **REST API** - see the API docs page in the app for endpoints and curl
  examples (info, merge, split, rotate, compress, extract-text).
- **CLI** - `pdfforge info|merge|split|compress|extract-text` for the
  terminal; run `pdfforge --help`.

## Privacy and safety

Uploads are size-limited (32 MB per request), validated as real PDFs,
written to a temporary folder and deleted after each job. Two-step tools
(forms, metadata, bookmarks) hold the upload under a random token until
the job finishes and sweep it after an hour. Nothing is kept permanently,
and there is no account or tracking. There is also no authentication -
do not expose PDFForge to the internet without your own access control.
