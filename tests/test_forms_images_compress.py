import io

import pytest
from PIL import Image

from pdfforge.compress import compress_pdf, repair_pdf
from pdfforge.core import PdfForgeError, pdf_info
from pdfforge.extract import extract_text
from pdfforge.forms import fill_form, list_form_fields
from pdfforge.images import images_to_pdf, pdf_pages_to_images
from tests.conftest import make_jpg, make_pdf, make_png


# ----- forms -----

def test_list_form_fields(sample_form):
    fields = list_form_fields(sample_form)
    names = {f["name"]: f["type"] for f in fields}
    assert names["full_name"] == "text"
    assert names["subscribe"] == "button"


def test_fill_form_values_read_back(sample_form):
    filled = fill_form(sample_form, {"full_name": "Ali Raza",
                                     "city": "Lahore",
                                     "subscribe": "/Yes"})
    values = {f["name"]: f["value"] for f in list_form_fields(filled)}
    assert values["full_name"] == "Ali Raza"
    assert values["city"] == "Lahore"
    assert values["subscribe"] == "/Yes"


def test_fill_form_flatten_removes_fields_keeps_values(sample_form):
    flat = fill_form(sample_form, {"full_name": "Ali Raza"}, flatten=True)
    assert list_form_fields(flat) == []
    assert "Ali Raza" in extract_text(flat)[0]["text"]


def test_fill_form_unknown_field(sample_form):
    with pytest.raises(PdfForgeError):
        fill_form(sample_form, {"nope": "x"})


def test_fill_form_no_fields(four_pages):
    with pytest.raises(PdfForgeError):
        fill_form(four_pages, {"x": "y"})


# ----- images to PDF -----

def test_images_to_pdf_fit():
    out = images_to_pdf([("a.png", make_png(320, 200)),
                         ("b.jpg", make_jpg(200, 200))], "fit")
    info = pdf_info(out)
    assert info["page_count"] == 2
    assert info["pages"][0]["width_pt"] == pytest.approx(320, abs=1)
    assert info["pages"][0]["height_pt"] == pytest.approx(200, abs=1)


def test_images_to_pdf_a4():
    out = images_to_pdf([("a.png", make_png(800, 600))], "a4")
    page = pdf_info(out)["pages"][0]
    assert page["width_pt"] == pytest.approx(595.28, abs=1)
    assert page["height_pt"] == pytest.approx(841.89, abs=1)


def test_images_to_pdf_rejects_bad_image():
    with pytest.raises(PdfForgeError):
        images_to_pdf([("x.png", b"not an image")])


def test_images_to_pdf_needs_images():
    with pytest.raises(PdfForgeError):
        images_to_pdf([])


# ----- PDF pages to images -----

def test_pdf_to_images_png_dimensions(four_pages):
    images = pdf_pages_to_images(four_pages, dpi=72, fmt="png")
    assert len(images) == 4
    name, raw = images[0]
    assert name.endswith(".png")
    with Image.open(io.BytesIO(raw)) as img:
        # A4 at 72 DPI is 595 x 842 pixels.
        assert img.width == pytest.approx(595, abs=2)
        assert img.height == pytest.approx(842, abs=2)


def test_pdf_to_images_dpi_scales(four_pages):
    low = pdf_pages_to_images(four_pages, dpi=72, spec="1")[0][1]
    high = pdf_pages_to_images(four_pages, dpi=144, spec="1")[0][1]
    with Image.open(io.BytesIO(low)) as a, Image.open(io.BytesIO(high)) as b:
        assert b.width == pytest.approx(a.width * 2, abs=3)


def test_pdf_to_images_jpg_selected_pages(four_pages):
    images = pdf_pages_to_images(four_pages, dpi=100, fmt="jpg", spec="2,4")
    assert len(images) == 2
    assert images[0][1][:3] == b"\xff\xd8\xff"
    assert "page2" in images[0][0]


def test_pdf_to_images_bad_dpi(four_pages):
    with pytest.raises(PdfForgeError):
        pdf_pages_to_images(four_pages, dpi=5000)


# ----- compress and repair -----

def test_compress_keeps_pages_and_text(sample_pdf):
    out, report = compress_pdf(sample_pdf)
    assert pdf_info(out)["page_count"] == 4
    assert "Chapter One" in extract_text(out)[0]["text"]
    assert report["compressed_bytes"] <= report["original_bytes"]
    assert report["saved_percent"] >= 0


def test_compress_uncompressed_pdf_shrinks():
    # A PDF full of repeated uncompressed text should shrink a lot.
    import io as _io
    from reportlab.pdfgen import canvas
    buffer = _io.BytesIO()
    c = canvas.Canvas(buffer, pageCompression=0)
    for _ in range(5):
        text = c.beginText(72, 720)
        for _line in range(40):
            text.textLine("Repeated line of text for compression testing.")
        c.drawText(text)
        c.showPage()
    c.save()
    out, report = compress_pdf(buffer.getvalue())
    assert report["saved_percent"] > 30
    assert pdf_info(out)["page_count"] == 5


def test_repair_recovers_broken_xref(sample_pdf):
    # Corrupt the cross-reference offsets: point startxref at nonsense.
    damaged = sample_pdf.replace(b"startxref", b"startxrex")
    # Also chop the trailer keyword so strict parsers choke.
    damaged = damaged.replace(b"trailer", b"trailex")
    out, report = repair_pdf(damaged, "damaged.pdf")
    assert report["pages_recovered"] == 4
    assert "Chapter One" in extract_text(out)[0]["text"]


def test_repair_zeroed_xref_offsets(sample_pdf):
    import re
    damaged = re.sub(rb"\n\d{10} 00000 n", b"\n0000000000 00000 n", sample_pdf)
    out, report = repair_pdf(damaged, "damaged.pdf")
    assert report["pages_recovered"] == 4
    assert pdf_info(out)["page_count"] == 4


def test_repair_missing_eof(sample_pdf):
    damaged = sample_pdf.replace(b"%%EOF", b"")
    out, report = repair_pdf(damaged, "cut.pdf")
    assert report["pages_recovered"] == 4


def test_repair_garbage_fails_honestly():
    with pytest.raises(PdfForgeError):
        repair_pdf(b"this was never a pdf, just text bytes", "junk.pdf")
