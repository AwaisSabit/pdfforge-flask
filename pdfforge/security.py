"""Password protection and unlocking."""

from __future__ import annotations

from pypdf import PdfWriter

from .core import PdfForgeError, open_reader, writer_to_bytes


def protect_pdf(data: bytes, user_password: str,
                owner_password: str | None = None,
                filename: str = "file",
                password: str | None = None) -> bytes:
    """Encrypt with AES-256. The user password is needed to open the file;
    the owner password (optional) controls permissions."""
    if not user_password:
        raise PdfForgeError("Enter a password to protect the PDF with.")
    reader = open_reader(data, filename, password)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(
        user_password=user_password,
        owner_password=owner_password or None,
        algorithm="AES-256",
    )
    return writer_to_bytes(writer)


def unlock_pdf(data: bytes, password: str,
               filename: str = "file") -> bytes:
    """Remove password protection, given the correct password."""
    if not password:
        raise PdfForgeError("Enter the PDF password to unlock it.")
    reader = open_reader(data, filename, password)
    if not reader.is_encrypted:
        raise PdfForgeError("This PDF is not password protected.")
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    return writer_to_bytes(writer)
