import io
import zipfile

from pdfforge.cli import main
from pdfforge.core import pdf_info
from tests.conftest import upload


def post(client, url, data, filename="doc.pdf", **form):
    payload = {"file": upload(data, filename)}
    payload.update(form)
    return client.post(url, data=payload, content_type="multipart/form-data")


def test_api_docs_page(client):
    body = client.get("/api/docs").get_data(as_text=True)
    assert "/api/merge" in body
    assert "curl" in body


def test_api_info(client, sample_pdf):
    response = post(client, "/api/info", sample_pdf, "s.pdf")
    assert response.status_code == 200
    assert response.json["page_count"] == 4
    assert response.json["metadata"]["title"] == "PDFForge Sample Document"


def test_api_info_bad_file_json_error(client):
    response = post(client, "/api/info", b"not a pdf", "x.pdf")
    assert response.status_code == 400
    assert "error" in response.json


def test_api_merge(client, sample_pdf):
    response = client.post(
        "/api/merge",
        data={"files": [upload(sample_pdf, "a.pdf"),
                        upload(sample_pdf, "b.pdf")]},
        content_type="multipart/form-data")
    assert pdf_info(response.data)["page_count"] == 8


def test_api_split_ranges(client, sample_pdf):
    response = post(client, "/api/split", sample_pdf, ranges="2-3")
    assert pdf_info(response.data)["page_count"] == 2


def test_api_split_every_n_zip(client, sample_pdf):
    response = post(client, "/api/split", sample_pdf, every_n="2")
    archive = zipfile.ZipFile(io.BytesIO(response.data))
    assert len(archive.namelist()) == 2


def test_api_rotate(client, four_pages):
    response = post(client, "/api/rotate", four_pages, angle="270", pages="1")
    assert pdf_info(response.data)["pages"][0]["rotation"] == 270


def test_api_compress_headers(client, sample_pdf):
    response = post(client, "/api/compress", sample_pdf)
    assert response.status_code == 200
    assert int(response.headers["X-Original-Size"]) == len(sample_pdf)
    assert int(response.headers["X-Compressed-Size"]) == len(response.data)
    assert pdf_info(response.data)["page_count"] == 4


def test_api_extract_text(client, sample_pdf):
    response = post(client, "/api/extract-text", sample_pdf)
    pages = response.json["pages"]
    assert len(pages) == 4
    assert "Chapter One" in pages[0]["text"]


# ----- CLI -----

def test_cli_info(tmp_path, sample_pdf, capsys):
    path = tmp_path / "s.pdf"
    path.write_bytes(sample_pdf)
    assert main(["info", str(path)]) == 0
    assert '"page_count": 4' in capsys.readouterr().out


def test_cli_merge(tmp_path, four_pages):
    a = tmp_path / "a.pdf"
    b = tmp_path / "b.pdf"
    out = tmp_path / "merged.pdf"
    a.write_bytes(four_pages)
    b.write_bytes(four_pages)
    assert main(["merge", str(a), str(b), "-o", str(out)]) == 0
    assert pdf_info(out.read_bytes())["page_count"] == 8


def test_cli_split_and_compress(tmp_path, sample_pdf):
    src = tmp_path / "s.pdf"
    src.write_bytes(sample_pdf)
    out = tmp_path / "pages.pdf"
    assert main(["split", str(src), "--ranges", "1-2", "-o", str(out)]) == 0
    assert pdf_info(out.read_bytes())["page_count"] == 2
    small = tmp_path / "small.pdf"
    assert main(["compress", str(src), "-o", str(small)]) == 0
    assert pdf_info(small.read_bytes())["page_count"] == 4


def test_cli_extract_text(tmp_path, sample_pdf, capsys):
    path = tmp_path / "s.pdf"
    path.write_bytes(sample_pdf)
    assert main(["extract-text", str(path)]) == 0
    assert "banana" in capsys.readouterr().out


def test_cli_missing_file(tmp_path, capsys):
    assert main(["info", str(tmp_path / "nope.pdf")]) == 1
    assert "Error" in capsys.readouterr().err
