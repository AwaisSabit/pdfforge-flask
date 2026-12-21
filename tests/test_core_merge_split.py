import io
import zipfile

import pytest

from pdfforge.core import (PdfForgeError, parse_page_ranges, pdf_info,
                           validate_pdf_bytes)
from pdfforge.extract import extract_text
from pdfforge.merge_split import (extract_pages, merge_pdfs, split_by_ranges,
                                  split_each_page, split_every_n, zip_parts)
from tests.conftest import make_pdf


def page_labels(data):
    return [entry["text"] for entry in extract_text(data)]


# ----- validation and info -----

def test_validate_rejects_non_pdf():
    with pytest.raises(PdfForgeError):
        validate_pdf_bytes(b"this is not a pdf at all", "x.pdf")


def test_validate_rejects_empty():
    with pytest.raises(PdfForgeError):
        validate_pdf_bytes(b"", "x.pdf")


def test_info_reports_pages_metadata_and_sizes(sample_pdf):
    info = pdf_info(sample_pdf, "sample.pdf")
    assert info["page_count"] == 4
    assert info["metadata"]["title"] == "PDFForge Sample Document"
    assert info["metadata"]["author"] == "PDFForge"
    assert info["encrypted"] is False
    assert info["has_bookmarks"] is True
    assert info["pages"][0]["width_mm"] == pytest.approx(210.0, abs=0.5)
    assert info["file_size_bytes"] == len(sample_pdf)


def test_info_rejects_corrupt_pdf():
    with pytest.raises(PdfForgeError):
        pdf_info(b"%PDF-1.4 garbage with no objects", "bad.pdf")


# ----- page ranges -----

def test_parse_ranges_basic():
    assert parse_page_ranges("1-3,5", 10) == [0, 1, 2, 4]


def test_parse_ranges_dedupes_and_keeps_order():
    assert parse_page_ranges("3,1-2,3", 10) == [2, 0, 1]


@pytest.mark.parametrize("spec", ["", "0", "11", "5-2", "a-b", "1-x", "-3"])
def test_parse_ranges_invalid(spec):
    with pytest.raises(PdfForgeError):
        parse_page_ranges(spec, 10)


# ----- merge -----

def test_merge_combines_in_order():
    a = make_pdf(["First doc page"])
    b = make_pdf(["Second doc one", "Second doc two"])
    merged = merge_pdfs([("a.pdf", a), ("b.pdf", b)])
    assert pdf_info(merged)["page_count"] == 3
    labels = page_labels(merged)
    assert "First doc" in labels[0]
    assert "Second doc two" in labels[2]


def test_merge_order_matters():
    a = make_pdf(["Doc A"])
    b = make_pdf(["Doc B"])
    merged = merge_pdfs([("b.pdf", b), ("a.pdf", a)])
    assert "Doc B" in page_labels(merged)[0]


def test_merge_needs_two_files():
    with pytest.raises(PdfForgeError):
        merge_pdfs([("a.pdf", make_pdf(["Only"]))])


def test_merge_rejects_bad_file():
    with pytest.raises(PdfForgeError):
        merge_pdfs([("a.pdf", make_pdf(["Ok"])), ("b.pdf", b"not a pdf")])


# ----- split -----

def test_extract_pages_by_range(four_pages):
    out = extract_pages(four_pages, "2,4")
    assert pdf_info(out)["page_count"] == 2
    labels = page_labels(out)
    assert "Bravo" in labels[0] and "Delta" in labels[1]


def test_extract_pages_invalid_range(four_pages):
    with pytest.raises(PdfForgeError):
        extract_pages(four_pages, "3-9")


def test_split_every_n(four_pages):
    parts = split_every_n(four_pages, 3)
    assert len(parts) == 2
    assert pdf_info(parts[0][1])["page_count"] == 3
    assert pdf_info(parts[1][1])["page_count"] == 1
    assert "pages-1-3" in parts[0][0]


def test_split_each_page(four_pages):
    parts = split_each_page(four_pages)
    assert len(parts) == 4
    assert all(pdf_info(data)["page_count"] == 1 for _name, data in parts)


def test_split_by_ranges(four_pages):
    parts = split_by_ranges(four_pages, "1-2,3-4")
    assert len(parts) == 2
    assert "Alpha" in page_labels(parts[0][1])[0]
    assert "Charlie" in page_labels(parts[1][1])[0]


def test_zip_parts_contains_files(four_pages):
    parts = split_each_page(four_pages)
    archive = zipfile.ZipFile(io.BytesIO(zip_parts(parts)))
    assert sorted(archive.namelist()) == sorted(name for name, _ in parts)
