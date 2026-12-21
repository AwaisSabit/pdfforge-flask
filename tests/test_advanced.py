import io

import pytest

from pdfforge.advanced import (add_attachment, extract_attachments,
                              flatten_pdf, highlight_search,
                              insert_blank_page, insert_pages_from,
                              list_attachments, reverse_pages,
                              scrub_metadata, two_up)
from pdfforge.core import PdfForgeError, pdf_info
from pdfforge.extract import extract_text
from pdfforge.forms import fill_form, list_form_fields
from tests.conftest import make_pdf, upload


def labels(data):
    return [e["text"] for e in extract_text(data)]


def test_insert_blank_page_middle(four_pages):
    out = insert_blank_page(four_pages, after_page=2)
    assert pdf_info(out)["page_count"] == 5
    texts = labels(out)
    assert "Bravo" in texts[1]
    assert texts[2].strip() == ""
    assert "Charlie" in texts[3]


def test_insert_blank_at_start_and_end(four_pages):
    assert pdf_info(insert_blank_page(four_pages, 0, count=2))["page_count"] == 6
    out = insert_blank_page(four_pages, 4)
    assert labels(out)[-1].strip() == ""


def test_insert_blank_bad_position(four_pages):
    with pytest.raises(PdfForgeError):
        insert_blank_page(four_pages, 99)


def test_insert_pages_from_other_pdf(four_pages):
    other = make_pdf(["Inserted page"])
    out = insert_pages_from(four_pages, other, after_page=1)
    assert pdf_info(out)["page_count"] == 5
    assert "Inserted" in labels(out)[1]


def test_reverse_pages(four_pages):
    out = reverse_pages(four_pages)
    texts = labels(out)
    assert "Delta" in texts[0] and "Alpha" in texts[3]


def test_scrub_metadata(sample_pdf):
    out = scrub_metadata(sample_pdf)
    meta = pdf_info(out)["metadata"]
    assert meta["title"] == ""
    assert meta["author"] == ""
    assert pdf_info(out)["page_count"] == 4


def test_highlight_search_counts_and_annotates(sample_pdf):
    out, hits = highlight_search(sample_pdf, "banana")
    assert hits == 2
    import pymupdf
    doc = pymupdf.open(stream=out, filetype="pdf")
    annots = sum(len(list(page.annots() or [])) for page in doc)
    doc.close()
    assert annots == 2


def test_highlight_search_not_found(sample_pdf):
    with pytest.raises(PdfForgeError):
        highlight_search(sample_pdf, "zebra")


def test_flatten_bakes_form(sample_form):
    filled = fill_form(sample_form, {"full_name": "Ali Raza"})
    flat = flatten_pdf(filled)
    assert list_form_fields(flat) == []
    assert "Ali Raza" in extract_text(flat)[0]["text"]


def test_attachments_round_trip(four_pages):
    with_att = add_attachment(four_pages, "notes.txt", b"hello attachment")
    items = list_attachments(with_att)
    assert items and items[0]["name"] == "notes.txt"
    files = extract_attachments(with_att)
    assert files[0][1] == b"hello attachment"
    assert pdf_info(with_att)["page_count"] == 4


def test_extract_attachments_none(four_pages):
    with pytest.raises(PdfForgeError):
        extract_attachments(four_pages)


def test_two_up_sheets(four_pages):
    out = two_up(four_pages)
    info = pdf_info(out)
    assert info["page_count"] == 2
    page = info["pages"][0]
    assert page["width_pt"] > page["height_pt"]  # landscape
    text = labels(out)[0]
    assert "Alpha" in text and "Bravo" in text


def test_two_up_odd_pages(sample_pdf):
    out = two_up(sample_pdf)
    assert pdf_info(out)["page_count"] == 2


# ----- web flows for the new tools -----

def test_insert_pages_web(client, four_pages):
    response = client.post(
        "/tools/insert-pages",
        data={"file": upload(four_pages), "mode": "blank",
              "after_page": "1", "count": "1"},
        content_type="multipart/form-data")
    assert pdf_info(response.data)["page_count"] == 5


def test_reverse_and_two_up_web(client, four_pages):
    response = client.post(
        "/tools/reverse-pages",
        data={"file": upload(four_pages)}, content_type="multipart/form-data")
    assert "Delta" in labels(response.data)[0]
    response = client.post(
        "/tools/two-up",
        data={"file": upload(four_pages)}, content_type="multipart/form-data")
    assert pdf_info(response.data)["page_count"] == 2


def test_highlight_web(client, sample_pdf):
    response = client.post(
        "/tools/highlight-search",
        data={"file": upload(sample_pdf), "query": "banana"},
        content_type="multipart/form-data")
    assert response.status_code == 200
    assert response.data[:5] == b"%PDF-"


def test_attachments_web_list(client, four_pages):
    with_att = add_attachment(four_pages, "notes.txt", b"hello")
    response = client.post(
        "/tools/attachments",
        data={"file": upload(with_att), "action": "list"},
        content_type="multipart/form-data")
    assert "notes.txt" in response.get_data(as_text=True)


def test_merge_with_bookmarks():
    from pdfforge.merge_split import merge_pdfs
    from pdfforge.metadata import list_bookmarks
    a = make_pdf(["Doc A one", "Doc A two"])
    b = make_pdf(["Doc B one"])
    merged = merge_pdfs([("alpha.pdf", a), ("beta.pdf", b)],
                        bookmark_each=True)
    marks = list_bookmarks(merged)
    assert [(m["title"], m["page"]) for m in marks] == [("alpha", 1),
                                                        ("beta", 3)]


def test_image_watermark(four_pages):
    from pdfforge.overlay import add_image_watermark
    from tests.conftest import make_png
    out = add_image_watermark(four_pages, make_png(400, 200), opacity=0.3)
    assert pdf_info(out)["page_count"] == 4
    import io as _io
    from pypdf import PdfReader
    reader = PdfReader(_io.BytesIO(out))
    assert len(list(reader.pages[0].images)) >= 1


def test_add_form_field_then_fill(four_pages):
    from pdfforge.advanced import add_form_field
    with_field = add_form_field(four_pages, "full_name", page_number=1)
    names = [f["name"] for f in list_form_fields(with_field)]
    assert "full_name" in names
    filled = fill_form(with_field, {"full_name": "Ali Raza"})
    values = {f["name"]: f["value"] for f in list_form_fields(filled)}
    assert values["full_name"] == "Ali Raza"


def test_add_sticky_note(four_pages):
    from pdfforge.advanced import add_sticky_note
    out = add_sticky_note(four_pages, "Check this page", page_number=2)
    import pymupdf
    doc = pymupdf.open(stream=out, filetype="pdf")
    annots = list(doc.load_page(1).annots() or [])
    assert len(annots) == 1
    assert "Check this page" in annots[0].info.get("content", "")
    doc.close()


def test_batch_extract_text(client, sample_pdf):
    import zipfile as _zip
    response = client.post(
        "/tools/batch",
        data={"files": [upload(sample_pdf, "a.pdf"),
                        upload(sample_pdf, "b.pdf")],
              "operation": "extract-text"},
        content_type="multipart/form-data")
    archive = _zip.ZipFile(io.BytesIO(response.data))
    assert "a.txt" in archive.namelist()
    assert "banana" in archive.read("a.txt").decode()


def test_compare_download_report(client):
    a = make_pdf(["Hello world"])
    b = make_pdf(["Hello brave world"])
    response = client.post(
        "/tools/compare",
        data={"file_a": upload(a, "a.pdf"), "file_b": upload(b, "b.pdf"),
              "download": "1"},
        content_type="multipart/form-data")
    assert "Lines added" in response.get_data(as_text=True)


def test_api_index(client):
    data = client.get("/api").json
    assert data["name"] == "PDFForge API"
    assert "POST /api/merge" in data["endpoints"]
