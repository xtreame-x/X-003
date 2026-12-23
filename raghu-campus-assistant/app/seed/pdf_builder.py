from __future__ import annotations

import textwrap


def _escape_pdf_text(text: str) -> str:
    # Ensure WinAnsi-safe ASCII characters in built-in Helvetica font streams
    cleaned = (
        text.replace("₹", "Rs. ")
        .replace("–", "-")
        .replace("—", "-")
        .replace("“", '"')
        .replace("”", '"')
        .replace("’", "'")
        .replace("·", "|")
    )
    cleaned = cleaned.encode("latin-1", errors="ignore").decode("latin-1")
    return cleaned.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_simple_pdf(title: str, pages: list[list[str]]) -> bytes:
    """Create a valid, multi-page PDF 1.4 document with Helvetica text streams.

    Pure Python (zero external dependencies). Produces standards-compliant xref
    tables so pdfplumber and standard PDF viewers parse every page accurately.
    """
    objects: list[bytes] = []

    def add_object(data: bytes) -> int:
        objects.append(data)
        return len(objects)

    # 1: Catalog placeholder, 2: Pages placeholder
    catalog_id = add_object(b"")
    pages_id = add_object(b"")
    font_regular_id = add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold_id = add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids: list[int] = []
    for page_idx, lines in enumerate(pages, start=1):
        stream_cmds: list[str] = ["BT"]
        y = 770

        if page_idx == 1:
            stream_cmds.append(f"/F2 15 Tf 50 {y} Td ({_escape_pdf_text(title)}) Tj")
            y -= 28
            stream_cmds.append(f"/F1 9 Tf 0 -22 Td ({_escape_pdf_text('Raghu Institute of Science and Technology - Official Circular')}) Tj")
            y -= 20
            stream_cmds.append("/F1 10 Tf 0 -18 Td () Tj")
            y -= 10
        else:
            stream_cmds.append(f"/F2 11 Tf 50 {y} Td ({_escape_pdf_text(f'{title} (Page {page_idx})')}) Tj")
            y -= 26

        # Reset text matrix cleanly for body lines
        stream_cmds.append("ET")
        for raw_line in lines:
            wrapped = textwrap.wrap(raw_line, width=88) if raw_line.strip() else [""]
            is_heading = raw_line.startswith("## ")
            font_key = "/F2" if is_heading else "/F1"
            font_size = 11 if is_heading else 10
            if is_heading:
                wrapped = textwrap.wrap(raw_line[3:], width=82)
            for wline in wrapped:
                if y < 55:
                    break
                stream_cmds.append(
                    f"BT {font_key} {font_size} Tf 50 {y} Td ({_escape_pdf_text(wline)}) Tj ET"
                )
                y -= 16 if is_heading else 14
            if not raw_line.strip():
                y -= 6

        # Footer
        stream_cmds.append(
            f"BT /F1 8 Tf 50 32 Td ({_escape_pdf_text(f'Official Knowledge Base Document | Page {page_idx} of {len(pages)}')}) Tj ET"
        )
        content_bytes = "\n".join(stream_cmds).encode("latin-1")
        content_obj = (
            f"<< /Length {len(content_bytes)} >>\nstream\n".encode("latin-1")
            + content_bytes
            + b"\nendstream"
        )
        content_id = add_object(content_obj)
        page_obj = (
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_regular_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("latin-1")
        page_ids.append(add_object(page_obj))

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("latin-1")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("latin-1"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(out)
