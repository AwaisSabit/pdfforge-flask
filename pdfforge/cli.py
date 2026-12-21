"""Small command-line interface over the same operations library.

The Flask app is the product; this CLI is a handy extra:
    pdfforge info report.pdf
    pdfforge merge a.pdf b.pdf -o merged.pdf
    pdfforge split report.pdf --ranges 1-3,5 -o pages.pdf
    pdfforge compress big.pdf -o small.pdf
    pdfforge extract-text report.pdf
"""

from __future__ import annotations

import argparse
import json
import sys

from .compress import compress_pdf
from .core import PdfForgeError, pdf_info
from .extract import extract_text
from .merge_split import extract_pages, merge_pdfs


def _read(path: str) -> tuple[str, bytes]:
    try:
        with open(path, "rb") as handle:
            return path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1], handle.read()
    except OSError as exc:
        raise PdfForgeError(f"Could not read {path}: {exc.strerror}") from None


def _write(path: str, data: bytes) -> None:
    with open(path, "wb") as handle:
        handle.write(data)
    print(f"Wrote {path} ({len(data)} bytes)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pdfforge",
                                     description="PDFForge command line tools")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("info", help="Show PDF information as JSON")
    p.add_argument("file")

    p = sub.add_parser("merge", help="Merge PDFs in order")
    p.add_argument("files", nargs="+")
    p.add_argument("-o", "--output", default="merged.pdf")

    p = sub.add_parser("split", help="Extract page ranges into one PDF")
    p.add_argument("file")
    p.add_argument("--ranges", required=True, help="For example 1-3,5")
    p.add_argument("-o", "--output", default="pages.pdf")

    p = sub.add_parser("compress", help="Compress a PDF")
    p.add_argument("file")
    p.add_argument("-o", "--output", default="compressed.pdf")

    p = sub.add_parser("extract-text", help="Print the text of each page")
    p.add_argument("file")

    args = parser.parse_args(argv)
    try:
        if args.command == "info":
            filename, data = _read(args.file)
            print(json.dumps(pdf_info(data, filename), indent=2))
        elif args.command == "merge":
            files = [_read(path) for path in args.files]
            _write(args.output, merge_pdfs(files))
        elif args.command == "split":
            filename, data = _read(args.file)
            _write(args.output, extract_pages(data, args.ranges, filename))
        elif args.command == "compress":
            filename, data = _read(args.file)
            output, report = compress_pdf(data, filename)
            _write(args.output, output)
            print(f"{report['original_size']} -> {report['compressed_size']} "
                  f"(saved {report['saved_percent']}%)")
        elif args.command == "extract-text":
            filename, data = _read(args.file)
            for entry in extract_text(data, filename):
                print(f"----- Page {entry['page']} -----")
                print(entry["text"])
    except PdfForgeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
