import io

import pytest
from pypdf import PdfReader

from pdfforge.core import PdfForgeError, pdf_info
from pdfforge.extract import (compare_pdfs, extract_images, extract_text,
                              extract_text_file, search_pdf)
from pdfforge.metadata import (add_bookmarks, edit_metadata, list_bookmarks,
                               parse_bookmark_lines, split_by_bookmarks)
from pdfforge.security import protect_pdf, unlock_pdf
from tests.conftest import make_pdf


# ----- metadata -----

def test_edit_metadata_round_trip(four_pages):
    out = edit_metadata(four_pages, {"title": "New Title",
                                     "author": "Ali Raza",
                                     "subject": "Testing",
                                     "keywords": "one, two"})
    meta = pdf_info(out)["metadata"]
    assert meta["title"] == "New Title"
    assert meta["author"] == "Ali Raza"
    assert meta["subject"] == "Testing"
    assert meta["keywords"] == "one, two"
    assert meta["producer"] == "PDFForge"


def test_edit_metadata_keeps_pages(four_pages):
    out = edit_metadata(four_pages, {"title": "X"})
    assert pdf_info(out)["page_count"] == 4


# ----- bookmarks -----

def test_list_bookmarks_from_sample(sample_pdf):
    marks = list_bookmarks(sample_pdf)
    assert len(marks) == 4
    assert marks[0]["page"] == 1
    assert "Chapter One" in marks[0]["title"]


def test_add_bookmarks(four_pages):
    out = add_bookmarks(four_pages, [("Start", 1), ("Middle", 3)])
    marks = list_bookmarks(out)
    assert [(m["title"], m["page"]) for m in marks] == [("Start", 1),
                                                        ("Middle", 3)]


def test_add_bookmarks_keeps_existing(sample_pdf):
    out = add_bookmarks(sample_pdf, [("Extra", 2)])
    titles = [m["title"] for m in list_bookmarks(out)]
    assert "Extra" in titles and len(titles) == 5


def test_add_bookmarks_bad_page(four_pages):
    with pytest.raises(PdfForgeError):
        add_bookmarks(four_pages, [("Nowhere", 42)])


def test_parse_bookmark_lines():
    assert parse_bookmark_lines("Intro | 1\nBody, 3\n") == [("Intro", 1),
                                                            ("Body", 3)]


def test_parse_bookmark_lines_bad():
    with pytest.raises(PdfForgeError):
        parse_bookmark_lines("No page here")


def test_split_by_bookmarks(sample_pdf):
    parts = split_by_bookmarks(sample_pdf, "sample.pdf")
    assert len(parts) == 4
    assert all(pdf_info(data)["page_count"] == 1 for _n, data in parts)
    assert "Chapter-One" in parts[0][0]


def test_split_by_bookmarks_without_bookmarks(four_pages):
    with pytest.raises(PdfForgeError):
        split_by_bookmarks(four_pages)


# ----- security -----

def test_protect_requires_password(four_pages):
    protected = protect_pdf(four_pages, "secret123")
    reader = PdfReader(io.BytesIO(protected))
    assert reader.is_encrypted
    with pytest.raises(PdfForgeError):
        pdf_info(protected)


def test_protect_then_open_with_password(four_pages):
    protected = protect_pdf(four_pages, "secret123")
    info = pdf_info(protected, password="secret123")
    assert info["page_count"] == 4
    assert info["encrypted"] is True


def test_wrong_password_rejected(four_pages):
    protected = protect_pdf(four_pages, "secret123")
    with pytest.raises(PdfForgeError):
        pdf_info(protected, password="wrong")


def test_unlock_removes_password(four_pages):
    protected = protect_pdf(four_pages, "secret123")
    unlocked = unlock_pdf(protected, "secret123")
    assert pdf_info(unlocked)["encrypted"] is False
    assert pdf_info(unlocked)["page_count"] == 4


def test_unlock_wrong_password(four_pages):
    protected = protect_pdf(four_pages, "secret123")
    with pytest.raises(PdfForgeError):
        unlock_pdf(protected, "nope")


def test_unlock_plain_pdf_refused(four_pages):
    with pytest.raises(PdfForgeError):
        unlock_pdf(four_pages, "whatever")


def test_protect_needs_password(four_pages):
    with pytest.raises(PdfForgeError):
        protect_pdf(four_pages, "")


# ----- extraction, search, compare -----

def test_extract_text_content(sample_pdf):
    pages = extract_text(sample_pdf)
    assert len(pages) == 4
    assert "Chapter One" in pages[0]["text"]


def test_extract_text_file(sample_pdf):
    raw = extract_text_file(sample_pdf).decode("utf-8")
    assert "----- Page 1 -----" in raw
    assert "banana" in raw


def test_extract_images_from_sample(sample_pdf):
    images = extract_images(sample_pdf, "sample.pdf")
    assert len(images) == 1
    name, raw = images[0]
    assert name.endswith(".png")
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"


def test_extract_images_none_found(four_pages):
    with pytest.raises(PdfForgeError):
        extract_images(four_pages)


def test_search_finds_hits_with_snippets(sample_pdf):
    result = search_pdf(sample_pdf, "banana")
    assert result["total_hits"] == 2
    assert result["pages_with_hits"] == 2
    assert any("banana" in s for m in result["matches"] for s in m["snippets"])


def test_search_case_insensitive(sample_pdf):
    assert search_pdf(sample_pdf, "BANANA")["total_hits"] == 2


def test_search_no_hits(sample_pdf):
    result = search_pdf(sample_pdf, "zebra")
    assert result["total_hits"] == 0
    assert result["matches"] == []


def test_compare_detects_changes():
    a = make_pdf(["Hello world", "Same page"], title="Version One")
    b = make_pdf(["Hello brave world", "Same page"], title="Version Two")
    result = compare_pdfs(a, b, "a.pdf", "b.pdf")
    assert result["first"]["page_count"] == 2
    assert result["metadata_differences"]["title"]["first"] == "Version One"
    assert result["pages"][0]["identical"] is False
    assert result["pages"][1]["identical"] is True
    assert result["total_added_lines"] >= 1
    assert result["total_removed_lines"] >= 1


def test_compare_identical(four_pages):
    result = compare_pdfs(four_pages, four_pages)
    assert result["total_added_lines"] == 0
    assert result["total_removed_lines"] == 0
    assert result["metadata_differences"] == {}
