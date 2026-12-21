"""AcroForm detection, filling and flattening.

Filling uses pypdf. Flattening uses PyMuPDF's bake(), which renders form
widgets and annotations into the page content so the values become part
of the page and the fields disappear.
"""

from __future__ import annotations

from pypdf import PdfWriter

from .core import PdfForgeError, open_reader, writer_to_bytes

FIELD_TYPES = {
    "/Tx": "text",
    "/Btn": "button",
    "/Ch": "choice",
    "/Sig": "signature",
}


def list_form_fields(data: bytes, filename: str = "file",
                     password: str | None = None) -> list[dict]:
    reader = open_reader(data, filename, password)
    fields = reader.get_fields() or {}
    result = []
    for name, field in fields.items():
        field_type = FIELD_TYPES.get(str(field.get("/FT")), "other")
        options = []
        raw_options = field.get("/Opt")
        if raw_options:
            for option in raw_options:
                if isinstance(option, (list, tuple)):
                    options.append(str(option[-1]))
                else:
                    options.append(str(option))
        value = field.get("/V")
        result.append({
            "name": str(name),
            "type": field_type,
            "value": "" if value is None else str(value),
            "options": options,
        })
    return result


def fill_form(data: bytes, values: dict, flatten: bool = False,
              filename: str = "file",
              password: str | None = None) -> bytes:
    reader = open_reader(data, filename, password)
    fields = reader.get_fields() or {}
    if not fields:
        raise PdfForgeError(
            "This PDF has no fillable form fields. "
            "It may be a flat/scanned form, which needs the Sign tool instead.")
    unknown = [name for name in values if name not in fields]
    if unknown:
        raise PdfForgeError(
            "Unknown form field(s): " + ", ".join(sorted(unknown)) + ".")
    writer = PdfWriter()
    writer.append(reader)
    writer.update_page_form_field_values(
        None, {name: str(value) for name, value in values.items()},
        auto_regenerate=True)
    filled = writer_to_bytes(writer)
    if flatten:
        filled = _flatten(filled)
    return filled


def _flatten(data: bytes) -> bytes:
    import pymupdf

    doc = pymupdf.open(stream=data, filetype="pdf")
    doc.bake()
    output = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return output
