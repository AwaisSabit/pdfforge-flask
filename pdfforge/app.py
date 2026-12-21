"""PDFForge Flask web application.

Upload safety: size limit, PDF content validation (not just extension),
sanitised filenames, uploads written to a dedicated temp folder and
deleted after each job. Two-step tools (forms, metadata, bookmarks)
keep the upload in that temp folder under a random token, deleted as
soon as the job finishes and swept after an hour.
"""

from __future__ import annotations

import io
import os
import secrets
import time
import zipfile

from flask import (Flask, abort, flash, jsonify, redirect, render_template,
                   request, send_file, session, url_for)
from werkzeug.utils import secure_filename

from . import __version__
from .advanced import (add_attachment, add_form_field, add_sticky_note,
                       extract_attachments, flatten_pdf,
                       highlight_search, insert_blank_page,
                       insert_pages_from, list_attachments, reverse_pages,
                       scrub_metadata, two_up)
from .compress import compress_pdf, repair_pdf
from .core import PdfForgeError, human_size, pdf_info, validate_pdf_bytes
from .extract import (compare_pdfs, extract_images, extract_text,
                      extract_text_file, search_pdf)
from .forms import fill_form, list_form_fields
from .images import images_to_pdf, pdf_pages_to_images
from .merge_split import (extract_pages, merge_pdfs, split_by_ranges,
                          split_each_page, split_every_n, zip_parts)
from .metadata import (add_bookmarks, edit_metadata, list_bookmarks,
                       parse_bookmark_lines, split_by_bookmarks)
from .overlay import (add_header_footer, add_image_watermark,
                      add_page_numbers, add_watermark,
                      stamp_signature)
from .sample import make_sample_form, make_sample_pdf
from .security import protect_pdf, unlock_pdf
from .transform import crop_pages, delete_pages, resize_pages, rotate_pages

TOOLS = [
    # slug, title, blurb, category
    ("merge", "Merge PDFs", "Combine several PDFs into one, in your order.", "Organise"),
    ("split", "Split PDF", "Extract page ranges or split into parts.", "Organise"),
    ("rotate", "Rotate Pages", "Turn pages 90, 180 or 270 degrees.", "Organise"),
    ("delete-pages", "Delete Pages", "Remove pages you do not need.", "Organise"),
    ("bookmarks", "Bookmarks", "View, add and split by bookmarks.", "Organise"),
    ("crop", "Crop Pages", "Trim margins from pages.", "Edit"),
    ("resize", "Resize Pages", "Change pages to A4, Letter and more.", "Edit"),
    ("watermark", "Watermark", "Stamp text across every page.", "Edit"),
    ("page-numbers", "Page Numbers", "Add page numbers in your style.", "Edit"),
    ("header-footer", "Header and Footer", "Add text with page, date and filename placeholders.", "Edit"),
    ("sign", "Sign PDF", "Stamp a visual signature on a page.", "Edit"),
    ("fill-forms", "Fill Forms", "Detect form fields and fill them in.", "Edit"),
    ("metadata", "Metadata", "View and edit title, author and more.", "Edit"),
    ("protect", "Protect PDF", "Add or remove a password.", "Secure"),
    ("extract-text", "Extract Text", "Pull the text out of a PDF.", "Extract"),
    ("extract-images", "Extract Images", "Pull embedded pictures out.", "Extract"),
    ("images-to-pdf", "Images to PDF", "Turn JPG/PNG images into a PDF.", "Convert"),
    ("pdf-to-images", "PDF to Images", "Render pages as PNG or JPG.", "Convert"),
    ("compress", "Compress PDF", "Shrink file size, honestly reported.", "Optimise"),
    ("repair", "Repair PDF", "Try to recover a damaged PDF.", "Optimise"),
    ("info", "PDF Info", "Pages, sizes, metadata, encryption.", "Inspect"),
    ("search", "Search in PDF", "Find text across all pages.", "Inspect"),
    ("compare", "Compare PDFs", "See what changed between two PDFs.", "Inspect"),
    ("insert-pages", "Insert Pages", "Add blank pages or pages from another PDF.", "Organise"),
    ("reverse-pages", "Reverse Page Order", "Flip the document back to front.", "Organise"),
    ("two-up", "2 Pages per Sheet", "Place two pages side by side for printing.", "Organise"),
    ("flatten", "Flatten PDF", "Bake form fields and annotations into the pages.", "Edit"),
    ("remove-metadata", "Remove Metadata", "Strip title, author and other info for privacy.", "Secure"),
    ("highlight-search", "Highlight Search", "Highlight every occurrence of a word.", "Inspect"),
    ("attachments", "Attachments", "List, extract or add embedded files.", "Extract"),
    ("add-form-field", "Add Form Field", "Make a flat PDF fillable.", "Edit"),
    ("add-note", "Add Sticky Note", "Attach a note annotation to a page.", "Edit"),
    ("batch", "Batch Mode", "One operation on many PDFs at once.", "Power tools"),
]
TOOL_SLUGS = {slug for slug, *_ in TOOLS}
CATEGORIES = []
for _slug, _title, _blurb, _cat in TOOLS:
    if _cat not in CATEGORIES:
        CATEGORIES.append(_cat)


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("PDFFORGE_SECRET_KEY", "dev-only-change-me"),
        MAX_CONTENT_LENGTH=32 * 1024 * 1024,
        TEMP_FOLDER=os.path.join(app.instance_path, "temp"),
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.config["TEMP_FOLDER"], exist_ok=True)

    # ---------- helpers ----------

    def sweep_temp():
        folder = app.config["TEMP_FOLDER"]
        cutoff = time.time() - 3600
        try:
            for name in os.listdir(folder):
                path = os.path.join(folder, name)
                if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                    os.unlink(path)
        except OSError:
            pass

    def read_uploads(field="files", pdf_only=True):
        """Read uploaded files via the temp folder; always cleaned up."""
        sweep_temp()
        uploads = [f for f in request.files.getlist(field) if f and f.filename]
        if not uploads:
            raise PdfForgeError("Choose a file to upload first.")
        results = []
        for upload in uploads:
            filename = secure_filename(upload.filename) or "upload.pdf"
            data = upload.read()
            if pdf_only:
                validate_pdf_bytes(data, filename)
            # Write through the dedicated temp folder, then delete.
            token = secrets.token_hex(8)
            path = os.path.join(app.config["TEMP_FOLDER"], token)
            try:
                with open(path, "wb") as handle:
                    handle.write(data)
                with open(path, "rb") as handle:
                    data = handle.read()
            finally:
                if os.path.exists(path):
                    os.unlink(path)
            results.append((filename, data))
        return results

    def read_one(field="file", pdf_only=True):
        return read_uploads(field, pdf_only=pdf_only)[0]

    def stash(data: bytes, filename: str) -> str:
        """Keep an upload for a two-step tool; returns a random token."""
        sweep_temp()
        token = secrets.token_hex(16)
        path = os.path.join(app.config["TEMP_FOLDER"], token + ".pdf")
        with open(path, "wb") as handle:
            handle.write(data)
        with open(path + ".name", "w", encoding="utf-8") as handle:
            handle.write(filename)
        return token

    def unstash(token: str, delete: bool = True):
        if not token or not all(ch in "0123456789abcdef" for ch in token):
            raise PdfForgeError("That upload has expired. Please upload again.")
        path = os.path.join(app.config["TEMP_FOLDER"], token + ".pdf")
        if not os.path.exists(path):
            raise PdfForgeError("That upload has expired. Please upload again.")
        with open(path, "rb") as handle:
            data = handle.read()
        filename = "document.pdf"
        if os.path.exists(path + ".name"):
            with open(path + ".name", encoding="utf-8") as handle:
                filename = handle.read().strip() or filename
        if delete:
            for suffix in ("", ".name"):
                if os.path.exists(path + suffix):
                    os.unlink(path + suffix)
        return filename, data

    def record_job(tool, filename, in_bytes, out_bytes):
        jobs = session.get("jobs", [])
        jobs.insert(0, {
            "tool": tool,
            "filename": filename,
            "in_size": human_size(in_bytes),
            "out_size": human_size(out_bytes),
            "when": time.strftime("%H:%M:%S"),
        })
        session["jobs"] = jobs[:10]

    def download(data: bytes, filename: str, mimetype="application/pdf"):
        return send_file(io.BytesIO(data), mimetype=mimetype,
                         as_attachment=True, download_name=filename)

    def out_name(filename: str, suffix: str) -> str:
        stem = filename.rsplit(".", 1)[0] if "." in filename else filename
        return f"{stem}-{suffix}.pdf"

    def password():
        return request.form.get("password") or None

    def form_float(name, default=0.0):
        raw = request.form.get(name, "").strip()
        if not raw:
            return default
        try:
            return float(raw)
        except ValueError:
            raise PdfForgeError(f'"{raw}" is not a valid number.') from None

    def form_int(name, default=0):
        raw = request.form.get(name, "").strip()
        if not raw:
            return default
        try:
            return int(raw)
        except ValueError:
            raise PdfForgeError(f'"{raw}" is not a valid whole number.') from None

    # ---------- pages ----------

    @app.route("/")
    def index():
        grouped = [(cat, [t for t in TOOLS if t[3] == cat])
                   for cat in CATEGORIES]
        return render_template("index.html", grouped=grouped,
                               jobs=session.get("jobs", []),
                               version=__version__)

    @app.route("/healthz")
    def healthz():
        return jsonify(status="ok", version=__version__)

    @app.route("/sample")
    def sample():
        return download(make_sample_pdf(), "pdfforge-sample.pdf")

    @app.route("/sample-form")
    def sample_form():
        return download(make_sample_form(), "pdfforge-sample-form.pdf")

    @app.route("/tools/<slug>", methods=["GET", "POST"])
    def tool(slug):
        if slug not in TOOL_SLUGS:
            abort(404)
        meta = next(t for t in TOOLS if t[0] == slug)
        if request.method == "GET":
            return render_template(f"tools/{slug}.html", tool=meta)
        try:
            return handle_tool(slug, meta)
        except PdfForgeError as exc:
            flash(str(exc), "error")
            return redirect(url_for("tool", slug=slug))

    def handle_tool(slug, meta):
        title = meta[1]
        if slug == "merge":
            files = read_uploads("files")
            output = merge_pdfs(files, password(),
                                bookmark_each=bool(request.form.get("bookmark_each")))
            record_job(title, f"{len(files)} files",
                       sum(len(d) for _, d in files), len(output))
            return download(output, "merged.pdf")

        if slug == "split":
            filename, data = read_one()
            mode = request.form.get("mode", "extract")
            if mode == "extract":
                output = extract_pages(data, request.form.get("ranges", ""),
                                       filename, password())
                record_job(title, filename, len(data), len(output))
                return download(output, out_name(filename, "extracted"))
            if mode == "every-n":
                parts = split_every_n(data, form_int("every_n", 1),
                                      filename, password())
            elif mode == "each":
                parts = split_each_page(data, filename, password())
            elif mode == "ranges-zip":
                parts = split_by_ranges(data, request.form.get("ranges", ""),
                                        filename, password())
            else:
                raise PdfForgeError("Choose a split mode.")
            output = zip_parts(parts)
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "parts")[:-4] + ".zip",
                            "application/zip")

        if slug == "rotate":
            filename, data = read_one()
            output = rotate_pages(data, form_int("angle", 90),
                                  request.form.get("pages") or None,
                                  filename, password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "rotated"))

        if slug == "delete-pages":
            filename, data = read_one()
            output = delete_pages(data, request.form.get("pages", ""),
                                  filename, password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "trimmed"))

        if slug == "crop":
            filename, data = read_one()
            output = crop_pages(
                data, left=form_float("left"), right=form_float("right"),
                top=form_float("top"), bottom=form_float("bottom"),
                spec=request.form.get("pages") or None,
                filename=filename, password=password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "cropped"))

        if slug == "resize":
            filename, data = read_one()
            output = resize_pages(data, request.form.get("size", "a4"),
                                  request.form.get("mode", "fit"),
                                  filename, password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "resized"))

        if slug == "watermark":
            filename, data = read_one()
            image_upload = request.files.get("watermark_image")
            if image_upload and image_upload.filename:
                output = add_image_watermark(
                    data, image_upload.read(),
                    opacity=form_float("opacity", 0.3),
                    filename=filename, password=password())
                record_job(title, filename, len(data), len(output))
                return download(output, out_name(filename, "watermarked"))
            output = add_watermark(
                data, request.form.get("text", ""),
                opacity=form_float("opacity", 0.25),
                angle=form_float("angle", 45),
                font_size=form_float("font_size", 60),
                colour=request.form.get("colour", "#888888"),
                filename=filename, password=password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "watermarked"))

        if slug == "page-numbers":
            filename, data = read_one()
            output = add_page_numbers(
                data, position=request.form.get("position", "bottom-center"),
                style=request.form.get("style", "page-of"),
                start_at=form_int("start_at", 1),
                filename=filename, password=password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "numbered"))

        if slug == "header-footer":
            filename, data = read_one()
            output = add_header_footer(
                data, header=request.form.get("header", ""),
                footer=request.form.get("footer", ""),
                filename=filename, password=password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "headed"))

        if slug == "sign":
            filename, data = read_one()
            image_upload = request.files.get("signature_image")
            image_bytes = None
            if image_upload and image_upload.filename:
                image_bytes = image_upload.read()
            output = stamp_signature(
                data, page_number=form_int("page", 1),
                position=request.form.get("position", "bottom-right"),
                width_pt=form_float("width", 180),
                signature_text=request.form.get("signature_text") or None,
                signature_image=image_bytes,
                filename=filename, password=password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "signed"))

        if slug == "metadata":
            step = request.form.get("step", "view")
            if step == "view":
                filename, data = read_one()
                info = pdf_info(data, filename, password())
                token = stash(data, filename)
                return render_template("tools/metadata.html", tool=meta,
                                       info=info, token=token)
            filename, data = unstash(request.form.get("token", ""))
            values = {key: request.form.get(key, "")
                      for key in ("title", "author", "subject", "keywords")}
            output = edit_metadata(data, values, filename)
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "metadata"))

        if slug == "bookmarks":
            step = request.form.get("step", "view")
            if step == "view":
                filename, data = read_one()
                marks = list_bookmarks(data, filename, password())
                info = pdf_info(data, filename, password())
                token = stash(data, filename)
                return render_template("tools/bookmarks.html", tool=meta,
                                       bookmarks=marks, info=info, token=token)
            if step == "split":
                filename, data = unstash(request.form.get("token", ""))
                parts = split_by_bookmarks(data, filename)
                output = zip_parts(parts)
                record_job(title, filename, len(data), len(output))
                return download(output,
                                out_name(filename, "chapters")[:-4] + ".zip",
                                "application/zip")
            filename, data = unstash(request.form.get("token", ""))
            entries = parse_bookmark_lines(request.form.get("entries", ""))
            output = add_bookmarks(data, entries, filename)
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "bookmarked"))

        if slug == "fill-forms":
            step = request.form.get("step", "detect")
            if step == "detect":
                filename, data = read_one()
                fields = list_form_fields(data, filename, password())
                if not fields:
                    raise PdfForgeError(
                        "This PDF has no fillable form fields. It may be a "
                        "flat or scanned form - the Sign tool can stamp "
                        "text and a signature onto it instead.")
                token = stash(data, filename)
                return render_template("tools/fill-forms.html", tool=meta,
                                       fields=fields, token=token,
                                       filename=filename)
            filename, data = unstash(request.form.get("token", ""))
            values = {}
            for key in request.form:
                if key.startswith("field__"):
                    values[key[len("field__"):]] = request.form[key]
            output = fill_form(data, values,
                               flatten=bool(request.form.get("flatten")),
                               filename=filename)
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "filled"))

        if slug == "protect":
            filename, data = read_one()
            action = request.form.get("action", "protect")
            if action == "protect":
                output = protect_pdf(
                    data, request.form.get("user_password", ""),
                    request.form.get("owner_password") or None,
                    filename, password())
                suffix = "protected"
            else:
                output = unlock_pdf(data, request.form.get("password", ""),
                                    filename)
                suffix = "unlocked"
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, suffix))

        if slug == "extract-text":
            filename, data = read_one()
            if request.form.get("download"):
                output = extract_text_file(data, filename, password())
                record_job(title, filename, len(data), len(output))
                stem = filename.rsplit(".", 1)[0]
                return download(output, f"{stem}.txt", "text/plain")
            pages = extract_text(data, filename, password())
            return render_template("tools/extract-text.html", tool=meta,
                                   pages=pages, filename=filename)

        if slug == "extract-images":
            filename, data = read_one()
            images = extract_images(data, filename, password())
            if len(images) == 1:
                name, raw = images[0]
                record_job(title, filename, len(data), len(raw))
                return download(raw, name, "application/octet-stream")
            output = zip_parts(images)
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "images")[:-4] + ".zip",
                            "application/zip")

        if slug == "images-to-pdf":
            images = read_uploads("files", pdf_only=False)
            output = images_to_pdf(images,
                                   request.form.get("page_size", "fit"))
            record_job(title, f"{len(images)} images",
                       sum(len(d) for _, d in images), len(output))
            return download(output, "images.pdf")

        if slug == "pdf-to-images":
            filename, data = read_one()
            images = pdf_pages_to_images(
                data, dpi=form_int("dpi", 150),
                fmt=request.form.get("format", "png"),
                spec=request.form.get("pages") or None,
                filename=filename, password=password())
            if len(images) == 1:
                name, raw = images[0]
                record_job(title, filename, len(data), len(raw))
                mime = "image/png" if name.endswith(".png") else "image/jpeg"
                return download(raw, name, mime)
            output = zip_parts(images)
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "pages")[:-4] + ".zip",
                            "application/zip")

        if slug == "compress":
            filename, data = read_one()
            output, report = compress_pdf(data, filename, password())
            record_job(title, filename, len(data), len(output))
            flash(f"Compressed {filename}: {report['original_size']} -> "
                  f"{report['compressed_size']} "
                  f"(saved {report['saved_percent']}%). {report['note']}",
                  "success")
            return download(output, out_name(filename, "compressed"))

        if slug == "repair":
            filename, data = read_one(pdf_only=False)
            output, report = repair_pdf(data, filename)
            record_job(title, filename, len(data), len(output))
            flash(f"Repaired {filename}: {report['pages_recovered']} page(s) "
                  f"recovered. {report['method']}", "success")
            return download(output, out_name(filename, "repaired"))

        if slug == "info":
            filename, data = read_one()
            info = pdf_info(data, filename, password())
            marks = list_bookmarks(data, filename, password())
            thumbs = []
            try:
                import base64

                import pymupdf
                doc = pymupdf.open(stream=data, filetype="pdf")
                if doc.needs_pass:
                    doc.authenticate(password() or "")
                for index in range(min(doc.page_count, 12)):
                    pix = doc.load_page(index).get_pixmap(
                        matrix=pymupdf.Matrix(0.35, 0.35), alpha=False)
                    thumbs.append(base64.b64encode(
                        pix.tobytes("png")).decode())
                doc.close()
            except Exception:
                thumbs = []
            return render_template("tools/info.html", tool=meta, info=info,
                                   bookmarks=marks, thumbs=thumbs)

        if slug == "search":
            filename, data = read_one()
            result = search_pdf(data, request.form.get("query", ""),
                                filename, password())
            return render_template("tools/search.html", tool=meta,
                                   result=result, filename=filename)

        if slug == "compare":
            name_a, data_a = read_one("file_a")
            name_b, data_b = read_one("file_b")
            result = compare_pdfs(data_a, data_b, name_a, name_b)
            if request.form.get("download"):
                lines = [f"Compare {name_a} vs {name_b}",
                         f"Pages: {result['first']['page_count']} vs "
                         f"{result['second']['page_count']}",
                         f"Lines added: {result['total_added_lines']}, "
                         f"removed: {result['total_removed_lines']}", ""]
                for page in result["pages"]:
                    lines.append(f"Page {page['page']}: "
                                 f"+{page['added_lines']} "
                                 f"-{page['removed_lines']}")
                    for sample in page["samples"]:
                        sign = "+" if sample["type"] == "added" else "-"
                        lines.append(f"  {sign} {sample['text']}")
                return download("\n".join(lines).encode("utf-8"),
                                "compare-report.txt", "text/plain")
            return render_template("tools/compare.html", tool=meta,
                                   result=result)

        if slug == "insert-pages":
            filename, data = read_one()
            after = form_int("after_page", 0)
            if request.form.get("mode") == "from-pdf":
                other_name, other = read_one("other_file")
                output = insert_pages_from(data, other, after, filename,
                                           other_name, password())
            else:
                output = insert_blank_page(data, after,
                                           form_int("count", 1),
                                           filename, password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "inserted"))

        if slug == "reverse-pages":
            filename, data = read_one()
            output = reverse_pages(data, filename, password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "reversed"))

        if slug == "two-up":
            filename, data = read_one()
            output = two_up(data, filename, password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "2up"))

        if slug == "flatten":
            filename, data = read_one()
            output = flatten_pdf(data, filename, password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "flattened"))

        if slug == "remove-metadata":
            filename, data = read_one()
            output = scrub_metadata(data, filename, password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "clean"))

        if slug == "highlight-search":
            filename, data = read_one()
            output, hits = highlight_search(
                data, request.form.get("query", ""), filename, password())
            record_job(title, filename, len(data), len(output))
            flash(f"Highlighted {hits} occurrence(s).", "success")
            return download(output, out_name(filename, "highlighted"))

        if slug == "attachments":
            filename, data = read_one()
            action = request.form.get("action", "list")
            if action == "list":
                items = list_attachments(data, filename, password())
                return render_template("tools/attachments.html", tool=meta,
                                       attachments=items, filename=filename)
            if action == "extract":
                files = extract_attachments(data, filename, password())
                if len(files) == 1:
                    name, raw = files[0]
                    record_job(title, filename, len(data), len(raw))
                    return download(raw, name, "application/octet-stream")
                output = zip_parts(files)
                record_job(title, filename, len(data), len(output))
                return download(output,
                                out_name(filename, "attachments")[:-4] + ".zip",
                                "application/zip")
            attach_name, attach_data = read_one("attachment", pdf_only=False)
            output = add_attachment(data, attach_name, attach_data,
                                    filename, password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "with-attachment"))

        if slug == "add-form-field":
            filename, data = read_one()
            output = add_form_field(
                data, request.form.get("field_name", ""),
                page_number=form_int("page", 1),
                position=request.form.get("position", "bottom-left"),
                filename=filename, password=password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "form"))

        if slug == "add-note":
            filename, data = read_one()
            output = add_sticky_note(
                data, request.form.get("note_text", ""),
                page_number=form_int("page", 1),
                filename=filename, password=password())
            record_job(title, filename, len(data), len(output))
            return download(output, out_name(filename, "noted"))

        if slug == "batch":
            return handle_batch(meta)

        abort(404)

    def handle_batch(meta):
        # Batch validates per file so one bad file is reported, not fatal.
        files = read_uploads("files", pdf_only=False)
        operation = request.form.get("operation", "compress")
        results: list[tuple[str, bytes]] = []
        report_lines = [f"PDFForge batch report - {operation}", ""]
        succeeded = 0
        for filename, data in files:
            try:
                if operation == "compress":
                    output, _report = compress_pdf(data, filename)
                    name = out_name(filename, "compressed")
                elif operation == "rotate":
                    output = rotate_pages(data, form_int("angle", 90),
                                          None, filename)
                    name = out_name(filename, "rotated")
                elif operation == "watermark":
                    output = add_watermark(
                        data, request.form.get("text", ""),
                        opacity=form_float("opacity", 0.25),
                        filename=filename)
                    name = out_name(filename, "watermarked")
                elif operation == "extract-text":
                    output = extract_text_file(data, filename)
                    name = filename.rsplit(".", 1)[0] + ".txt"
                elif operation == "protect":
                    output = protect_pdf(
                        data, request.form.get("user_password", ""),
                        None, filename)
                    name = out_name(filename, "protected")
                else:
                    raise PdfForgeError("Choose a batch operation.")
                results.append((name, output))
                succeeded += 1
                report_lines.append(
                    f"OK    {filename} -> {name} "
                    f"({human_size(len(data))} -> {human_size(len(output))})")
            except PdfForgeError as exc:
                report_lines.append(f"FAIL  {filename}: {exc}")
        if not results:
            raise PdfForgeError(
                "Every file failed. " + " ".join(report_lines[2:]))
        report_lines.append("")
        report_lines.append(f"{succeeded} of {len(files)} file(s) succeeded.")
        results.append(("batch-report.txt",
                        "\n".join(report_lines).encode("utf-8")))
        output = zip_parts(results)
        record_job(meta[1], f"{len(files)} files",
                   sum(len(d) for _, d in files), len(output))
        flash(f"Batch {operation}: {succeeded} of {len(files)} file(s) "
              "succeeded. Details are in batch-report.txt inside the zip.",
              "success")
        return download(output, "pdfforge-batch.zip", "application/zip")

    # ---------- REST API ----------

    @app.route("/api")
    def api_index():
        return jsonify(
            name="PDFForge API", version=__version__,
            endpoints={
                "POST /api/info": "PDF info as JSON",
                "POST /api/merge": "Merge PDFs (files field)",
                "POST /api/split": "Extract ranges or split every N",
                "POST /api/rotate": "Rotate pages",
                "POST /api/compress": "Compress with size headers",
                "POST /api/extract-text": "Per-page text as JSON",
            },
            docs="/api/docs")

    @app.route("/api/docs")
    def api_docs():
        return render_template("api_docs.html", version=__version__)

    def api_error(exc):
        return jsonify(error=str(exc)), 400

    @app.route("/api/info", methods=["POST"])
    def api_info():
        try:
            filename, data = read_one()
            return jsonify(pdf_info(data, filename,
                                    request.form.get("password") or None))
        except PdfForgeError as exc:
            return api_error(exc)

    @app.route("/api/merge", methods=["POST"])
    def api_merge():
        try:
            files = read_uploads("files")
            return download(merge_pdfs(files), "merged.pdf")
        except PdfForgeError as exc:
            return api_error(exc)

    @app.route("/api/split", methods=["POST"])
    def api_split():
        try:
            filename, data = read_one()
            if request.form.get("every_n"):
                parts = split_every_n(data, form_int("every_n", 1), filename)
                return download(zip_parts(parts), "parts.zip",
                                "application/zip")
            output = extract_pages(data, request.form.get("ranges", ""),
                                   filename)
            return download(output, out_name(filename, "extracted"))
        except PdfForgeError as exc:
            return api_error(exc)

    @app.route("/api/rotate", methods=["POST"])
    def api_rotate():
        try:
            filename, data = read_one()
            output = rotate_pages(data, form_int("angle", 90),
                                  request.form.get("pages") or None, filename)
            return download(output, out_name(filename, "rotated"))
        except PdfForgeError as exc:
            return api_error(exc)

    @app.route("/api/compress", methods=["POST"])
    def api_compress():
        try:
            filename, data = read_one()
            output, report = compress_pdf(data, filename)
            response = download(output, out_name(filename, "compressed"))
            response.headers["X-Original-Size"] = str(report["original_bytes"])
            response.headers["X-Compressed-Size"] = str(
                report["compressed_bytes"])
            response.headers["X-Saved-Percent"] = str(report["saved_percent"])
            return response
        except PdfForgeError as exc:
            return api_error(exc)

    @app.route("/api/extract-text", methods=["POST"])
    def api_extract_text():
        try:
            filename, data = read_one()
            return jsonify(filename=filename,
                           pages=extract_text(data, filename))
        except PdfForgeError as exc:
            return api_error(exc)

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    @app.errorhandler(404)
    def not_found(_error):
        if request.path.startswith("/api/"):
            return jsonify(error="Not found."), 404
        return render_template("404.html"), 404

    @app.errorhandler(413)
    def too_large(_error):
        message = "That upload is too large. The limit is 32 MB per request."
        if request.path.startswith("/api/"):
            return jsonify(error=message), 413
        flash(message, "error")
        return redirect(url_for("index"))

    return app
