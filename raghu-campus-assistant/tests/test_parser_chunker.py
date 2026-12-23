from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from app.core.security import resolve_safe_storage_path, sanitize_filename, validate_file_content
from app.seed.pdf_builder import build_simple_pdf
from app.services.chunker import chunk_pages
from app.services.parser import extract_document_pages


def _make_minimal_docx(paragraphs: list[str]) -> bytes:
    body_xml = "".join(
        f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc_xml.encode("utf-8"))
    return buf.getvalue()


def test_pdf_builder_and_parser_roundtrip(tmp_path: Path) -> None:
    pdf_bytes = build_simple_pdf(
        "Sample Transport Circular",
        [
            [
                "## Section 1: College Bus Routes",
                "Campus bus service runs from Visakhapatnam RTC Complex at 7:45 AM.",
                "Annual bus pass fee is Rs. 14,000 payable at the Transport Desk.",
            ]
        ],
    )
    pdf_path = tmp_path / "transport.pdf"
    pdf_path.write_bytes(pdf_bytes)

    pages = extract_document_pages(pdf_path)
    assert len(pages) == 1
    assert "14,000" in pages[0].text
    chunks = chunk_pages(pages, title="Sample Transport Circular")
    assert chunks
    assert chunks[0].section_label == "Sec 1"


def test_docx_validation_and_extraction(tmp_path: Path) -> None:
    docx_bytes = _make_minimal_docx([
        "Section 1: Library Hours",
        "Central Library remains open from 8:30 AM to 7:00 PM on working days.",
    ])
    safe_name, ctype, sha = validate_file_content("library_hours.docx", docx_bytes, 1024 * 1024)
    assert safe_name == "library_hours.docx"
    assert "wordprocessingml" in ctype
    assert len(sha) == 64

    docx_path = tmp_path / safe_name
    docx_path.write_bytes(docx_bytes)
    pages = extract_document_pages(docx_path)
    assert "8:30 AM to 7:00 PM" in pages[0].text


def test_security_rejects_spoofed_pdf_and_traversal(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="PDF file signature"):
        validate_file_content("fake.pdf", b"not actually a pdf", 1024 * 1024)

    with pytest.raises(ValueError, match="Unsupported file type"):
        sanitize_filename("malware.exe")

    assert sanitize_filename("../../etc/fee_schedule.pdf") == "fee_schedule.pdf"

    with pytest.raises(ValueError, match="path traversal"):
        resolve_safe_storage_path(tmp_path, "../outside.pdf")
