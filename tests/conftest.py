import io

import pytest
from PIL import Image
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.pdfgen import canvas

from pdfforge.app import create_app
from pdfforge.sample import make_sample_form, make_sample_pdf


def make_pdf(labels, pagesize=A4, title=None):
    """A real PDF with one big label per page."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=pagesize)
    if title:
        c.setTitle(title)
    for label in labels:
        c.setFont("Helvetica-Bold", 24)
        c.drawString(72, 720, label)
        c.showPage()
    c.save()
    return buffer.getvalue()


def make_png(width=320, height=200, colour=(200, 80, 40)):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, format="PNG")
    return buffer.getvalue()


def make_jpg(width=200, height=200):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (40, 80, 200)).save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture
def sample_pdf():
    return make_sample_pdf()


@pytest.fixture
def sample_form():
    return make_sample_form()


@pytest.fixture
def four_pages():
    return make_pdf(["Alpha page", "Bravo page", "Charlie page", "Delta page"],
                    title="Four Pages")


@pytest.fixture
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "TEMP_FOLDER": str(tmp_path / "temp"),
    })


@pytest.fixture
def client(app):
    return app.test_client()


def upload(data, filename="doc.pdf"):
    return (io.BytesIO(data), filename)
