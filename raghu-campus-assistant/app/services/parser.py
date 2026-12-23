from __future__ import annotations

import io
import logging
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

import pdfplumber

logger = logging.getLogger(__name__)

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str


def extract_document_pages(file_path: Path) -> list[ExtractedPage]:
    """Extract structured page text from PDF, DOCX, or TXT circulars."""
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        return _extract_pdf(file_path)
    if ext == ".docx":
        return _extract_docx(file_path)
    if ext == ".txt":
        return _extract_txt(file_path)
    raise ValueError(f"Unsupported file extension for extraction: {ext}")


def _extract_pdf(file_path: Path) -> list[ExtractedPage]:
    pages: list[ExtractedPage] = []
    try:
        with pdfplumber.open(file_path) as pdf:
            for idx, page in enumerate(pdf.pages, start=1):
                raw_text = page.extract_text() or ""
                # Also extract tables if present so fee/timetable matrices are searchable
                table_lines: list[str] = []
                try:
                    for table in page.extract_tables() or []:
                        for row in table:
                            cells = [c.strip().replace("\n", " ") for c in row if c and c.strip()]
                            if cells:
                                table_lines.append(" | ".join(cells))
                except Exception:
                    logger.debug("Table extraction skipped on page %d of %s", idx, file_path.name)

                combined = raw_text.strip()
                if table_lines:
                    table_block = "\n".join(table_lines)
                    if table_block not in combined:
                        combined = f"{combined}\n{table_block}".strip()
                if combined:
                    pages.append(ExtractedPage(page_number=idx, text=combined))
    except Exception as exc:
        logger.warning("pdfplumber failed on %s (%s); attempting pdfminer fallback.", file_path.name, exc)
        pages = _extract_pdf_pdfminer_fallback(file_path)

    if not pages:
        raise ValueError("No readable text could be extracted from the PDF circular.")
    return pages


def _extract_pdf_pdfminer_fallback(file_path: Path) -> list[ExtractedPage]:
    from pdfminer.high_level import extract_text

    text = (extract_text(str(file_path)) or "").strip()
    if not text:
        return []
    raw_pages = [p.strip() for p in text.split("\x0c") if p.strip()]
    return [ExtractedPage(page_number=i, text=p) for i, p in enumerate(raw_pages, start=1)]


def _extract_docx(file_path: Path) -> list[ExtractedPage]:
    """Extract paragraphs and tables from DOCX using stdlib zipfile + XML parser."""
    data = file_path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
        xml_bytes = zf.read("word/document.xml")

    root = ET.fromstring(xml_bytes)
    body = root.find(f"{_W_NS}body")
    if body is None:
        raise ValueError("DOCX file has no document body.")

    lines: list[str] = []
    for child in body:
        tag = child.tag
        if tag == f"{_W_NS}p":
            texts = [t.text for t in child.iter(f"{_W_NS}t") if t.text]
            paragraph = "".join(texts).strip()
            if paragraph:
                lines.append(paragraph)
        elif tag == f"{_W_NS}tbl":
            for row in child.findall(f"{_W_NS}tr"):
                cells: list[str] = []
                for cell in row.findall(f"{_W_NS}tc"):
                    cell_text = " ".join(
                        "".join(t.text for t in p.iter(f"{_W_NS}t") if t.text).strip()
                        for p in cell.findall(f"{_W_NS}p")
                    ).strip()
                    if cell_text:
                        cells.append(cell_text)
                if cells:
                    lines.append(" | ".join(cells))

    full_text = "\n".join(lines).strip()
    if not full_text:
        raise ValueError("No readable text could be extracted from the DOCX circular.")
    return [ExtractedPage(page_number=1, text=full_text)]


def _extract_txt(file_path: Path) -> list[ExtractedPage]:
    text = file_path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        raise ValueError("Uploaded text circular is empty.")
    return [ExtractedPage(page_number=1, text=text)]
