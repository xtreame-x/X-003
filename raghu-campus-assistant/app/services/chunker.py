from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.multilingual import normalize_and_expand, tokenize
from app.services.parser import ExtractedPage

_SECTION_HEADING_RE = re.compile(
    r"^(?:##\s*)?(Section\s+\d+|Sec\.?\s*\d+|Clause\s+\d+|Rule\s+\d+)(?:\s*[:\-–—]\s*(.*))?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    page_number: int
    section_label: str | None
    content: str
    normalized_content: str
    token_count: int


def chunk_pages(
    pages: list[ExtractedPage],
    title: str,
    max_chars: int = 550,
    overlap_lines: int = 1,
) -> list[TextChunk]:
    """Split extracted pages into citation-preserving semantic chunks.

    Each section heading (e.g., 'Section 4: Night Gate Closing') starts a new
    logical chunk so student citations report exact labels like 'Sec 4'.
    """
    chunks: list[TextChunk] = []
    chunk_idx = 0

    for page in pages:
        raw_lines = [line.strip() for line in page.text.splitlines() if line.strip()]
        # Strip pure header/footer banner lines inserted by PDF generators
        lines = [
            ln
            for ln in raw_lines
            if not ln.lower().startswith("official knowledge base document")
            and "raghu institute of science and technology - official circular" not in ln.lower()
            and ln.lower() != title.strip().lower()
        ]

        current_section: str | None = None
        current_lines: list[str] = []
        current_len = 0

        def flush() -> None:
            nonlocal chunk_idx, current_lines, current_len
            # Preserve newline after section heading so answer extraction separates heading cleanly
            text = "\n".join(current_lines).strip() if len(current_lines) > 1 and _SECTION_HEADING_RE.match(current_lines[0]) else " ".join(current_lines).strip()
            if not text:
                current_lines = []
                current_len = 0
                return
            # Include document title + section heading context in normalized embedding text
            prefix = f"{title} {current_section or ''}".strip()
            norm = normalize_and_expand(f"{prefix} {text}")
            tok_count = len(tokenize(text))
            chunks.append(
                TextChunk(
                    chunk_index=chunk_idx,
                    page_number=page.page_number,
                    section_label=current_section,
                    content=text.replace("\n", " — ", 1).replace("\n", " ") if "\n" in text else text,
                    normalized_content=norm,
                    token_count=tok_count,
                )
            )
            chunk_idx += 1
            current_lines = []
            current_len = 0

        for line in lines:
            match = _SECTION_HEADING_RE.match(line)
            if match:
                flush()
                raw_sec = match.group(1)
                # Normalize "Section 4" -> "Sec 4" to match compact citation chip style
                sec_num = re.search(r"\d+", raw_sec)
                current_section = f"Sec {sec_num.group(0)}" if sec_num else raw_sec.title()
                heading_text = line.removeprefix("##").strip()
                current_lines.append(heading_text)
                current_len += len(heading_text) + 1
                continue

            if current_len > 0 and current_len + len(line) > max_chars:
                carry = current_lines[-overlap_lines:] if overlap_lines > 0 else []
                flush()
                current_lines.extend(carry)
                current_len = sum(len(x) + 1 for x in current_lines)

            current_lines.append(line)
            current_len += len(line) + 1

        flush()

    return chunks
