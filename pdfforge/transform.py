"""Page transforms: rotate, delete, crop and resize."""

from __future__ import annotations

from pypdf import PdfWriter, Transformation

from .core import PdfForgeError, open_reader, parse_page_ranges, writer_to_bytes

PAGE_SIZES = {
    "a4": (595.28, 841.89),
    "letter": (612.0, 792.0),
    "a5": (419.53, 595.28),
    "legal": (612.0, 1008.0),
}


def rotate_pages(data: bytes, angle: int, spec: str | None = None,
                 filename: str = "file", password: str | None = None) -> bytes:
    """Rotate selected pages (or all) clockwise by 90, 180 or 270 degrees."""
    if angle not in (90, 180, 270, -90):
        raise PdfForgeError("Rotation must be 90, 180 or 270 degrees.")
    reader = open_reader(data, filename, password)
    if spec and str(spec).strip():
        targets = set(parse_page_ranges(spec, len(reader.pages)))
    else:
        targets = set(range(len(reader.pages)))
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index in targets:
            page.rotate(angle)
        writer.add_page(page)
    return writer_to_bytes(writer)


def delete_pages(data: bytes, spec: str, filename: str = "file",
                 password: str | None = None) -> bytes:
    reader = open_reader(data, filename, password)
    remove = set(parse_page_ranges(spec, len(reader.pages)))
    if len(remove) >= len(reader.pages):
        raise PdfForgeError("You cannot delete every page - the PDF would be empty.")
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index not in remove:
            writer.add_page(page)
    return writer_to_bytes(writer)


def crop_pages(data: bytes, left: float = 0, right: float = 0,
               top: float = 0, bottom: float = 0,
               spec: str | None = None, filename: str = "file",
               password: str | None = None) -> bytes:
    """Crop margins (in points; 72 pt = 1 inch) from selected pages.

    Cropping changes the visible page box. The cropped-away content is
    hidden, not erased from the file - see the README limitations.
    """
    for label, value in (("left", left), ("right", right),
                         ("top", top), ("bottom", bottom)):
        if value < 0:
            raise PdfForgeError(f"The {label} crop cannot be negative.")
    if left == right == top == bottom == 0:
        raise PdfForgeError("Enter at least one crop amount greater than zero.")
    reader = open_reader(data, filename, password)
    if spec and str(spec).strip():
        targets = set(parse_page_ranges(spec, len(reader.pages)))
    else:
        targets = set(range(len(reader.pages)))
    writer = PdfWriter()
    for index, page in enumerate(reader.pages):
        if index in targets:
            box = page.mediabox
            new_left = float(box.left) + left
            new_right = float(box.right) - right
            new_bottom = float(box.bottom) + bottom
            new_top = float(box.top) - top
            if new_right - new_left < 36 or new_top - new_bottom < 36:
                raise PdfForgeError(
                    f"That crop leaves page {index + 1} almost nothing. "
                    "Use smaller crop amounts."
                )
            for target_box in (page.mediabox, page.cropbox):
                target_box.lower_left = (new_left, new_bottom)
                target_box.upper_right = (new_right, new_top)
        writer.add_page(page)
    return writer_to_bytes(writer)


def resize_pages(data: bytes, size_name: str, mode: str = "fit",
                 filename: str = "file", password: str | None = None) -> bytes:
    """Resize every page to a standard size.

    mode "fit" scales content proportionally and centres it;
    mode "stretch" scales content to fill the new page exactly.
    """
    key = (size_name or "").lower()
    if key not in PAGE_SIZES:
        raise PdfForgeError(
            "Choose a page size: " + ", ".join(sorted(PAGE_SIZES)).upper() + "."
        )
    if mode not in ("fit", "stretch"):
        raise PdfForgeError("Resize mode must be 'fit' or 'stretch'.")
    target_w, target_h = PAGE_SIZES[key]
    reader = open_reader(data, filename, password)
    writer = PdfWriter()
    for page in reader.pages:
        src_w = float(page.mediabox.width)
        src_h = float(page.mediabox.height)
        if mode == "stretch":
            scale_x, scale_y = target_w / src_w, target_h / src_h
            offset_x = offset_y = 0.0
        else:
            scale = min(target_w / src_w, target_h / src_h)
            scale_x = scale_y = scale
            offset_x = (target_w - src_w * scale) / 2
            offset_y = (target_h - src_h * scale) / 2
        new_page = writer.add_blank_page(width=target_w, height=target_h)
        transform = Transformation().scale(scale_x, scale_y).translate(
            offset_x, offset_y)
        new_page.merge_transformed_page(page, transform)
    return writer_to_bytes(writer)
