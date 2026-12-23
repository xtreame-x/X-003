from __future__ import annotations

import logging
import textwrap
import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.core.security import resolve_safe_storage_path

logger = logging.getLogger(__name__)

# PDFium C library calls are not universally thread-safe across concurrent renders.
_PDFIUM_LOCK = threading.Lock()
_THUMB_WIDTH = 680
_THUMB_HEIGHT = 540


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


class ThumbnailService:
    """Generates and disk-caches front-page template PNG thumbnails for circulars."""

    def __init__(self, storage_dir: Path) -> None:
        self.storage_dir = storage_dir.resolve()
        self.cache_dir = (self.storage_dir / "_thumbnails").resolve()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._gen_lock = threading.Lock()

    def _thumb_path(self, doc_id: str, version: int) -> Path:
        safe_id = "".join(ch for ch in doc_id if ch.isalnum() or ch == "-")
        return resolve_safe_storage_path(self.cache_dir, f"{safe_id}_v{int(version)}_z2.png")

    def cleanup_document_thumbnails(self, doc_id: str) -> None:
        safe_id = "".join(ch for ch in doc_id if ch.isalnum() or ch == "-")
        for p in self.cache_dir.glob(f"{safe_id}_v*.png"):
            try:
                p.unlink(missing_ok=True)
            except OSError:
                logger.debug("Could not remove stale thumbnail %s", p.name)

    def get_or_create_thumbnail(
        self,
        *,
        doc_id: str,
        version: int,
        stored_path: str,
        title: str,
        category: str,
        filename: str,
        excerpt: str = "",
    ) -> Path:
        target = self._thumb_path(doc_id, version)
        if target.exists() and target.stat().st_size > 0:
            return target

        with self._gen_lock:
            # Double-check after acquiring lock so concurrent requests never double-render
            if target.exists() and target.stat().st_size > 0:
                return target

            source_path = resolve_safe_storage_path(self.storage_dir, stored_path)
            img: Image.Image | None = None
            if source_path.suffix.lower() == ".pdf" and source_path.exists():
                img = self._render_pdf_first_page(source_path)

            if img is None:
                img = self._render_template_card(
                    title=title,
                    category=category,
                    filename=filename,
                    excerpt=excerpt,
                )

            tmp = target.with_suffix(".png.tmp")
            img.save(tmp, format="PNG", optimize=True)
            tmp.replace(target)
            return target

    def _render_pdf_first_page(self, pdf_path: Path) -> Image.Image | None:
        try:
            import pypdfium2 as pdfium

            with _PDFIUM_LOCK:
                pdf = pdfium.PdfDocument(str(pdf_path))
                try:
                    if len(pdf) == 0:
                        return None
                    page = pdf[0]
                    page_w, page_h = page.get_size()
                    # Render at crisp high width then crop top readable portion (trim empty margins)
                    scale = max(1.4, min(3.0, ((_THUMB_WIDTH * 1.18) / max(page_w, 1.0))))
                    bitmap = page.render(scale=scale)
                    pil_img = bitmap.to_pil().convert("RGB")
                finally:
                    pdf.close()

            w, h = pil_img.size
            # Slightly zoom in on printable text area (skip tiny outer PDF whitespace)
            left = int(w * 0.05)
            right = int(w * 0.95)
            top = int(h * 0.025)
            crop_h = int((right - left) * (_THUMB_HEIGHT / _THUMB_WIDTH))
            bottom = min(h, top + crop_h)
            cropped = pil_img.crop((left, top, right, bottom))
            canvas = cropped.resize((_THUMB_WIDTH, _THUMB_HEIGHT), Image.Resampling.LANCZOS)
            draw = ImageDraw.Draw(canvas)
            draw.rectangle([0, _THUMB_HEIGHT - 4, _THUMB_WIDTH, _THUMB_HEIGHT], fill=(13, 92, 99))
            return canvas
        except Exception as exc:
            logger.warning("PDF thumbnail render failed for %s (%s); using template card.", pdf_path.name, exc)
            return None

    def _render_template_card(
        self,
        *,
        title: str,
        category: str,
        filename: str,
        excerpt: str,
    ) -> Image.Image:
        img = Image.new("RGB", (_THUMB_WIDTH, _THUMB_HEIGHT), (255, 255, 255))
        draw = ImageDraw.Draw(img)

        # Header institutional teal bar
        draw.rectangle([0, 0, _THUMB_WIDTH, 92], fill=(0, 67, 73))
        draw.rectangle([0, 92, _THUMB_WIDTH, 98], fill=(203, 228, 231))

        font_org = _load_font(13, bold=True)
        font_cat = _load_font(12, bold=True)
        font_title = _load_font(22, bold=True)
        font_body = _load_font(14, bold=False)
        font_foot = _load_font(11, bold=False)

        draw.text((26, 24), "RAGHU INSTITUTE OF SCIENCE & TECHNOLOGY", fill=(203, 228, 231), font=font_org)
        draw.text((26, 48), "OFFICIAL CIRCULAR", fill=(255, 255, 255), font=_load_font(18, bold=True))

        # Category badge
        badge_text = (category or "GENERAL").upper()
        badge_w = max(84, len(badge_text) * 9 + 24)
        draw.rounded_rectangle([26, 120, 26 + badge_w, 148], radius=14, fill=(203, 228, 231))
        draw.text((38, 127), badge_text, fill=(0, 67, 73), font=font_cat)

        # Title lines
        y = 172
        for line in textwrap.wrap(title or filename, width=28)[:4]:
            draw.text((26, y), line, fill=(25, 28, 29), font=font_title)
            y += 30

        draw.line([26, y + 12, _THUMB_WIDTH - 26, y + 12], fill=(191, 200, 201), width=2)
        y += 30

        body_src = excerpt.strip() or "Click to open the full official document and verify all dates, schedules, and instructions."
        for line in textwrap.wrap(body_src, width=44)[:9]:
            if y > _THUMB_HEIGHT - 80:
                break
            draw.text((26, y), line, fill=(63, 72, 74), font=font_body)
            y += 22

        # Footer strip
        draw.rectangle([0, _THUMB_HEIGHT - 44, _THUMB_WIDTH, _THUMB_HEIGHT], fill=(242, 244, 244))
        ext = Path(filename).suffix.upper().lstrip(".") or "DOC"
        draw.text((26, _THUMB_HEIGHT - 28), f"{ext} • Official Knowledge Base Document", fill=(75, 98, 101), font=font_foot)
        return img
