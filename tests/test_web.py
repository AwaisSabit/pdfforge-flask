import io
import re
import zipfile

from pdfforge.app import TOOLS
from pdfforge.core import pdf_info
from pdfforge.forms import list_form_fields
from tests.conftest import make_jpg, make_pdf, make_png, upload


def post_file(client, url, data, filename="doc.pdf", **form):
    payload = {"file": upload(data, filename)}
    payload.update(form)
    return client.post(url, data=payload,
                       content_type="multipart/form-data")


# ----- pages -----

def test_home_lists_all_tools(client):
    body = client.get("/").get_data(as_text=True)
    for slug, title, _blurb, _cat in TOOLS:
        assert title in body
        assert f"/tools/{slug}" in body


def test_every_tool_page_loads(client):
    for slug, _title, _blurb, _cat in TOOLS:
        assert client.get(f"/tools/{slug}").status_code == 200, slug


def test_unknown_tool_404(client):
    assert client.get("/tools/nope").status_code == 404


def test_healthz(client):
    assert client.get("/healthz").json["status"] == "ok"


def test_sample_downloads(client):
    sample = client.get("/sample")
    assert sample.status_code == 200
    assert pdf_info(sample.data)["page_count"] == 4
    form = client.get("/sample-form")
    assert list_form_fields(form.data)


def test_dark_mode_toggle_present(client):
    body = client.get("/").get_data(as_text=True)
    assert "theme-toggle" in body


# ----- tool flows -----

def test_merge_flow(client, sample_pdf):
    response = client.post(
        "/tools/merge",
        data={"files": [upload(sample_pdf, "a.pdf"),
                        upload(sample_pdf, "b.pdf")]},
        content_type="multipart/form-data")
    assert response.status_code == 200
    assert pdf_info(response.data)["page_count"] == 8


def test_split_extract_flow(client, sample_pdf):
    response = post_file(client, "/tools/split", sample_pdf,
                         mode="extract", ranges="1-2")
    assert pdf_info(response.data)["page_count"] == 2


def test_split_zip_flow(client, sample_pdf):
    response = post_file(client, "/tools/split", sample_pdf,
                         mode="every-n", every_n="2")
    archive = zipfile.ZipFile(io.BytesIO(response.data))
    assert len(archive.namelist()) == 2


def test_rotate_flow(client, four_pages):
    response = post_file(client, "/tools/rotate", four_pages,
                         angle="90", pages="1")
    assert pdf_info(response.data)["pages"][0]["rotation"] == 90


def test_watermark_flow(client, four_pages):
    response = post_file(client, "/tools/watermark", four_pages,
                         text="DRAFT", opacity="0.3", angle="45",
                         font_size="60", colour="#888888")
    assert response.status_code == 200
    assert response.data[:5] == b"%PDF-"


def test_protect_and_unlock_flow(client, four_pages):
    protected = post_file(client, "/tools/protect", four_pages,
                          action="protect", user_password="secret123")
    assert pdf_info(protected.data, password="secret123")["encrypted"]
    unlocked = post_file(client, "/tools/protect", protected.data,
                         action="unlock", password="secret123")
    assert pdf_info(unlocked.data)["encrypted"] is False


def test_wrong_password_shows_error(client, four_pages):
    protected = post_file(client, "/tools/protect", four_pages,
                          action="protect", user_password="secret123")
    response = post_file(client, "/tools/protect", protected.data,
                         action="unlock", password="wrong")
    assert response.status_code == 302  # redirected back with a flash error


def test_wrong_file_type_shows_error(client):
    response = post_file(client, "/tools/merge", b"hello", "notes.txt")
    assert response.status_code in (302, 400)


def test_corrupt_pdf_shows_error(client):
    response = post_file(client, "/tools/info",
                         b"%PDF-1.4 nonsense objects here", "bad.pdf")
    assert response.status_code == 302


def test_info_flow(client, sample_pdf):
    body = post_file(client, "/tools/info", sample_pdf).get_data(as_text=True)
    assert "PDFForge Sample Document" in body
    assert "Chapter One" in body  # bookmarks listed


def test_extract_text_flow(client, sample_pdf):
    body = post_file(client, "/tools/extract-text",
                     sample_pdf).get_data(as_text=True)
    assert "banana" in body


def test_search_flow(client, sample_pdf):
    body = post_file(client, "/tools/search", sample_pdf,
                     query="banana").get_data(as_text=True)
    assert "2 hit(s)" in body


def test_compare_flow(client):
    a = make_pdf(["Hello world"])
    b = make_pdf(["Hello brave world"])
    response = client.post(
        "/tools/compare",
        data={"file_a": upload(a, "a.pdf"), "file_b": upload(b, "b.pdf")},
        content_type="multipart/form-data")
    body = response.get_data(as_text=True)
    assert "Comparison" in body
    assert "brave" in body


def test_images_to_pdf_flow(client):
    response = client.post(
        "/tools/images-to-pdf",
        data={"files": [upload(make_png(), "a.png"),
                        upload(make_jpg(), "b.jpg")],
              "page_size": "a4"},
        content_type="multipart/form-data")
    assert pdf_info(response.data)["page_count"] == 2


def test_pdf_to_images_flow(client, sample_pdf):
    response = post_file(client, "/tools/pdf-to-images", sample_pdf,
                         dpi="72", format="png", pages="1")
    assert response.data[:8] == b"\x89PNG\r\n\x1a\n"


def test_sign_flow(client, four_pages):
    response = post_file(client, "/tools/sign", four_pages,
                         signature_text="Ali Raza", page="1",
                         position="bottom-right", width="180")
    assert response.status_code == 200
    assert response.data[:5] == b"%PDF-"


def test_batch_flow_with_report(client, four_pages):
    response = client.post(
        "/tools/batch",
        data={"files": [upload(four_pages, "one.pdf"),
                        upload(four_pages, "two.pdf"),
                        upload(b"not a pdf", "bad.pdf")],
              "operation": "compress"},
        content_type="multipart/form-data")
    archive = zipfile.ZipFile(io.BytesIO(response.data))
    names = archive.namelist()
    assert "batch-report.txt" in names
    report = archive.read("batch-report.txt").decode()
    assert "2 of 3" in report
    assert "FAIL" in report and "bad.pdf" in report


def test_fill_forms_two_step_flow(client, sample_form):
    step1 = post_file(client, "/tools/fill-forms", sample_form,
                      step="detect")
    body = step1.get_data(as_text=True)
    assert "full_name" in body
    token = re.search(r'name="token" value="([0-9a-f]+)"', body).group(1)
    step2 = client.post("/tools/fill-forms", data={
        "step": "fill", "token": token,
        "field__full_name": "Ali Raza", "field__city": "Lahore",
        "field__subscribe": "/Yes",
    })
    values = {f["name"]: f["value"] for f in list_form_fields(step2.data)}
    assert values["full_name"] == "Ali Raza"
    assert values["city"] == "Lahore"


def test_metadata_two_step_flow(client, sample_pdf):
    step1 = post_file(client, "/tools/metadata", sample_pdf, step="view")
    body = step1.get_data(as_text=True)
    token = re.search(r'name="token" value="([0-9a-f]+)"', body).group(1)
    step2 = client.post("/tools/metadata", data={
        "step": "edit", "token": token, "title": "Edited Title",
        "author": "Ali Raza", "subject": "", "keywords": "",
    })
    assert pdf_info(step2.data)["metadata"]["title"] == "Edited Title"


def test_bookmarks_split_flow(client, sample_pdf):
    step1 = post_file(client, "/tools/bookmarks", sample_pdf, step="view")
    body = step1.get_data(as_text=True)
    assert "Chapter One" in body
    token = re.search(r'name="token" value="([0-9a-f]+)"', body).group(1)
    step2 = client.post("/tools/bookmarks",
                        data={"step": "split", "token": token})
    archive = zipfile.ZipFile(io.BytesIO(step2.data))
    assert len(archive.namelist()) == 4


def test_recent_jobs_recorded(client, sample_pdf):
    client.post("/tools/merge",
                data={"files": [upload(sample_pdf, "a.pdf"),
                                upload(sample_pdf, "b.pdf")]},
                content_type="multipart/form-data")
    body = client.get("/").get_data(as_text=True)
    assert "Recent jobs" in body
    assert "Merge PDFs" in body


def test_upload_size_limit(app):
    app.config["MAX_CONTENT_LENGTH"] = 1024
    client = app.test_client()
    big = b"%PDF-" + b"x" * 5000
    response = post_file(client, "/api/info", big)
    assert response.status_code == 413
