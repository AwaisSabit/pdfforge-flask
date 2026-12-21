import pytest
from pypdf import PdfReader
import io

from pdfforge.core import PdfForgeError, pdf_info
from pdfforge.extract import extract_text
from pdfforge.overlay import (add_header_footer, add_page_numbers,
                              add_watermark, stamp_signature)
from pdfforge.transform import (crop_pages, delete_pages, resize_pages,
                                rotate_pages)
from tests.conftest import make_pdf, make_png


def rotations(data):
    return [p["rotation"] for p in pdf_info(data)["pages"]]


def all_text(data):
    return "\n".join(e["text"] for e in extract_text(data))


# ----- rotate / delete -----

def test_rotate_all_pages(four_pages):
    assert rotations(rotate_pages(four_pages, 90)) == [90, 90, 90, 90]


def test_rotate_selected_pages_only(four_pages):
    assert rotations(rotate_pages(four_pages, 180, spec="2,4")) == [0, 180, 0, 180]


def test_rotate_rejects_bad_angle(four_pages):
    with pytest.raises(PdfForgeError):
        rotate_pages(four_pages, 45)


def test_delete_pages(four_pages):
    out = delete_pages(four_pages, "2,4")
    assert pdf_info(out)["page_count"] == 2
    text = all_text(out)
    assert "Alpha" in text and "Charlie" in text and "Bravo" not in text


def test_delete_all_pages_refused(four_pages):
    with pytest.raises(PdfForgeError):
        delete_pages(four_pages, "1-4")


# ----- crop / resize -----

def test_crop_shrinks_page_box(four_pages):
    out = crop_pages(four_pages, left=72, top=72)
    page = pdf_info(out)["pages"][0]
    assert page["width_pt"] == pytest.approx(595.28 - 72, abs=1)
    assert page["height_pt"] == pytest.approx(841.89 - 72, abs=1)


def test_crop_too_much_refused(four_pages):
    with pytest.raises(PdfForgeError):
        crop_pages(four_pages, left=500, right=500)


def test_crop_zero_refused(four_pages):
    with pytest.raises(PdfForgeError):
        crop_pages(four_pages)


def test_resize_to_letter_fit(four_pages):
    out = resize_pages(four_pages, "letter", "fit")
    page = pdf_info(out)["pages"][0]
    assert page["width_pt"] == pytest.approx(612, abs=1)
    assert page["height_pt"] == pytest.approx(792, abs=1)
    assert "Alpha" in all_text(out)


def test_resize_stretch_keeps_text(four_pages):
    out = resize_pages(four_pages, "a5", "stretch")
    assert pdf_info(out)["pages"][0]["width_pt"] == pytest.approx(419.53, abs=1)
    assert "Bravo" in all_text(out)


def test_resize_bad_size(four_pages):
    with pytest.raises(PdfForgeError):
        resize_pages(four_pages, "tabloid")


# ----- overlays -----

def test_watermark_text_present_on_every_page(four_pages):
    out = add_watermark(four_pages, "CONFIDENTIAL", opacity=0.3)
    for entry in extract_text(out):
        assert "CONFIDENTIAL" in entry["text"]


def test_watermark_needs_text(four_pages):
    with pytest.raises(PdfForgeError):
        add_watermark(four_pages, "  ")


def test_watermark_bad_opacity(four_pages):
    with pytest.raises(PdfForgeError):
        add_watermark(four_pages, "X", opacity=2)


def test_page_numbers_added(four_pages):
    out = add_page_numbers(four_pages, style="page-of")
    texts = [e["text"] for e in extract_text(out)]
    assert "Page 1 of 4" in texts[0]
    assert "Page 4 of 4" in texts[3]


def test_page_numbers_start_at(four_pages):
    out = add_page_numbers(four_pages, style="number", start_at=5)
    assert "5" in extract_text(out)[0]["text"]


def test_header_footer_placeholders(four_pages):
    out = add_header_footer(four_pages, header="Report {date}",
                            footer="Page {page} of {pages} - {filename}",
                            filename="report.pdf")
    first = extract_text(out)[0]["text"]
    assert "Page 1 of 4 - report.pdf" in first
    assert "Report 20" in first  # year of the date


def test_header_footer_needs_text(four_pages):
    with pytest.raises(PdfForgeError):
        add_header_footer(four_pages)


def test_signature_text_stamped_on_chosen_page(four_pages):
    out = stamp_signature(four_pages, page_number=2,
                          signature_text="Ali Raza")
    texts = [e["text"] for e in extract_text(out)]
    assert "Ali Raza" in texts[1]
    assert "Ali Raza" not in texts[0]


def test_signature_image_stamped(four_pages):
    out = stamp_signature(four_pages, page_number=1,
                          signature_image=make_png(300, 100))
    reader = PdfReader(io.BytesIO(out))
    assert len(list(reader.pages[0].images)) >= 1


def test_signature_bad_page(four_pages):
    with pytest.raises(PdfForgeError):
        stamp_signature(four_pages, page_number=99, signature_text="Ali")


def test_signature_needs_input(four_pages):
    with pytest.raises(PdfForgeError):
        stamp_signature(four_pages, page_number=1)
