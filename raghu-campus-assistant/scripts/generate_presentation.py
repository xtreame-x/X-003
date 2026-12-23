"""Generates a polished 10-slide presentation for Raghu Campus Assistant."""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Brand Palette (Raghu Campus Assistant Design System)
TEAL_DARK = RGBColor(0x00, 0x43, 0x49)
TEAL_MID = RGBColor(0x0D, 0x5C, 0x63)
TEAL_SOFT = RGBColor(0xCB, 0xE4, 0xE7)
BG_LIGHT = RGBColor(0xF8, 0xFA, 0xFA)
CARD_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BORDER_GRAY = RGBColor(0xBF, 0xC8, 0xC9)
TEXT_DARK = RGBColor(0x19, 0x1C, 0x1D)
TEXT_MUTED = RGBColor(0x3F, 0x48, 0x4A)
AMBER = RGBColor(0x8C, 0x4A, 0x00)
AMBER_BG = RGBColor(0xFF, 0xEC, 0xD6)
GREEN_BG = RGBColor(0xD6, 0xF5, 0xE3)
GREEN_DARK = RGBColor(0x0B, 0x46, 0x29)
RED_DARK = RGBColor(0xBA, 0x1A, 0x1A)

FONT_SERIF = "Georgia"
FONT_SANS = "Segoe UI"


def set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, left, top, width, height, fill_color: RGBColor, line_color: RGBColor | None = None, rounded: bool = False):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, left, top, width, height)
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_color
    if line_color is not None:
        shp.line.color.rgb = line_color
        shp.line.width = Pt(1)
    else:
        shp.line.fill.background()
    if rounded and shp.adjustments:
        shp.adjustments[0] = 0.05
    return shp


def add_text(slide, left, top, width, height, text: str, *, size=16, bold=False, color=TEXT_DARK, font=FONT_SANS, align=PP_ALIGN.LEFT):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return box


def add_bullets(slide, left, top, width, height, items: list[str], *, size=15, color=TEXT_DARK):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(10)
        run = p.add_run()
        run.text = f"•  {item}"
        run.font.name = FONT_SANS
        run.font.size = Pt(size)
        run.font.color.rgb = color
    return box


def add_header(slide, kicker: str, title: str, slide_num: int, total: int = 10) -> None:
    set_bg(slide, BG_LIGHT)
    add_rect(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.1), TEAL_DARK)
    add_text(slide, Inches(0.7), Inches(0.35), Inches(8), Inches(0.3), kicker.upper(), size=11, bold=True, color=TEAL_MID)
    add_text(slide, Inches(0.7), Inches(0.62), Inches(11.8), Inches(0.65), title, size=30, bold=True, color=TEAL_DARK, font=FONT_SERIF)
    add_rect(slide, Inches(0.7), Inches(1.32), Inches(11.933), Inches(0.02), BORDER_GRAY)
    add_text(slide, Inches(0.7), Inches(7.05), Inches(9), Inches(0.3), "Raghu Institute of Science & Technology  ·  Raghu Campus Assistant", size=10, color=TEXT_MUTED)
    add_text(slide, Inches(11.3), Inches(7.05), Inches(1.3), Inches(0.3), f"{slide_num} / {total}", size=10, bold=True, color=TEAL_MID, align=PP_ALIGN.RIGHT)


def build_deck(output_path: Path) -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # SLIDE 1 — Title
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, TEAL_DARK)
    add_rect(s1, Inches(0), Inches(6.55), Inches(13.333), Inches(0.95), TEAL_MID)
    add_rect(s1, Inches(0.85), Inches(1.45), Inches(1.1), Inches(0.08), AMBER_BG)
    add_text(s1, Inches(0.85), Inches(1.75), Inches(11.5), Inches(1.2), "Raghu Campus Assistant", size=50, bold=True, color=CARD_WHITE, font=FONT_SERIF)
    add_text(s1, Inches(0.85), Inches(2.95), Inches(10.5), Inches(1.0), "24/7 Bilingual Campus Helpdesk, Official Circular Library\n& Privacy-First Student Support Platform", size=22, color=TEAL_SOFT)
    add_text(s1, Inches(0.85), Inches(4.55), Inches(10), Inches(0.5), "Raghu Institute of Science & Technology  ·  Andhra Pradesh, India", size=15, bold=True, color=AMBER_BG)
    add_text(s1, Inches(0.85), Inches(6.82), Inches(11), Inches(0.4), "English  ·  తెలుగు  ·  Tenglish   |   Zero-PII Anonymous Q&A   |   Strict Official-Document Grounding", size=14, color=CARD_WHITE)

    # SLIDE 2 — Problem & Need
    s2 = prs.slides.add_slide(blank)
    add_header(s2, "01 · Problem Statement", "Why Students & Parents Need a Trusted Campus Assistant", 2)
    cards = [
        ("After-Hours Questions", "Fee deadlines, exam timetables, hostel curfews, and Bonafide steps are asked late at night when the office desk is closed.", TEAL_DARK),
        ("Language Barrier", "Students & parents naturally ask in English, Telugu (తెలుగు), or mixed Tenglish — rigid keyword portals miss their intent.", TEAL_MID),
        ("AI Hallucination Risk", "Generic chatbots invent wrong dates or fines. Campus policies demand 100% verbatim citations to official PDFs.", AMBER),
        ("Privacy Anxiety", "Students hesitate to enter Aadhaar numbers, roll numbers, or passwords into third-party portals.", RED_DARK),
    ]
    for i, (heading, body, accent) in enumerate(cards):
        col = i % 2
        row = i // 2
        x = Inches(0.75 + col * 6.05)
        y = Inches(1.8 + row * 2.35)
        add_rect(s2, x, y, Inches(5.75), Inches(2.05), CARD_WHITE, BORDER_GRAY, rounded=True)
        add_rect(s2, x, y, Inches(0.14), Inches(2.05), accent)
        add_text(s2, x + Inches(0.4), y + Inches(0.32), Inches(5.1), Inches(0.45), heading, size=20, bold=True, color=accent, font=FONT_SERIF)
        add_text(s2, x + Inches(0.4), y + Inches(0.88), Inches(5.05), Inches(0.95), body, size=15, color=TEXT_MUTED)

    # SLIDE 3 — Platform Modules
    s3 = prs.slides.add_slide(blank)
    add_header(s3, "02 · Solution Overview", "Five Integrated Experiences in One Clean Web App", 3)
    modules = [
        ("Chatbot", "Anonymous English / Telugu / Tenglish Q&A with highlighted source hovercards and strict fallback."),
        ("Circulars Library", "Time-sorted PDF front-page gallery showing who uploaded & when, with large serif Easy Read view."),
        ("Info & Alerts Tab", "Sudden urgent notifications, exam/fee reminders, holiday notices, and campus office timings."),
        ("Complaint Box", "Anonymous reporting for genuine issues; secondary Gmail OTP confirmation for flagged spam."),
        ("Admin Portal", "JWT-protected dashboard to upload/replace PDFs, review complaints, and publish live alerts."),
    ]
    for i, (title, desc) in enumerate(modules):
        y = Inches(1.65 + i * 1.0)
        add_rect(s3, Inches(0.75), y, Inches(11.83), Inches(0.82), CARD_WHITE, BORDER_GRAY, rounded=True)
        add_rect(s3, Inches(0.95), y + Inches(0.2), Inches(2.4), Inches(0.42), TEAL_DARK if i % 2 == 0 else TEAL_MID, rounded=True)
        add_text(s3, Inches(0.95), y + Inches(0.27), Inches(2.4), Inches(0.3), title, size=14, bold=True, color=CARD_WHITE, align=PP_ALIGN.CENTER)
        add_text(s3, Inches(3.6), y + Inches(0.24), Inches(8.6), Inches(0.42), desc, size=15, color=TEXT_DARK)

    # SLIDE 4 — Privacy & Zero-PII
    s4 = prs.slides.add_slide(blank)
    add_header(s4, "03 · Privacy & Trust (DPDP Aligned)", "Zero Personal Data Collection by Design", 4)
    add_rect(s4, Inches(0.75), Inches(1.75), Inches(5.75), Inches(4.7), CARD_WHITE, BORDER_GRAY, rounded=True)
    add_text(s4, Inches(1.1), Inches(2.05), Inches(5.0), Inches(0.45), "What Is Actively Blocked First", size=20, bold=True, color=RED_DARK, font=FONT_SERIF)
    add_bullets(s4, Inches(1.1), Inches(2.65), Inches(5.0), Inches(3.5), [
        "12-digit Aadhaar numbers (plain or spaced) & Telugu ఆధార్ queries",
        "PAN cards, mobile numbers, email addresses, and roll numbers",
        "Passwords, OTPs, and personal record / attendance requests",
        "Blocked BEFORE embedding, caching, logging, or external AI calls",
    ], size=15)

    add_rect(s4, Inches(6.85), Inches(1.75), Inches(5.75), Inches(4.7), CARD_WHITE, BORDER_GRAY, rounded=True)
    add_text(s4, Inches(7.2), Inches(2.05), Inches(5.0), Inches(0.45), "What Makes It Safe", size=20, bold=True, color=GREEN_DARK, font=FONT_SERIF)
    add_bullets(s4, Inches(7.2), Inches(2.65), Inches(5.0), Inches(3.5), [
        "Zero student accounts or login gates required to ask questions",
        "No raw queries or IP addresses stored in the database",
        "Daily metrics store ONLY anonymous aggregate counts",
        "Optional Gemini calls pass store=False for zero retention",
    ], size=15)

    # SLIDE 5 — Bilingual RAG Pipeline
    s5 = prs.slides.add_slide(blank)
    add_header(s5, "04 · Intelligence & Grounding", "How Answers Stay Accurate & Verifiable", 5)
    steps = [
        ("1. Ingest", "Staff upload PDF, DOCX, or TXT circulars. Magic-byte & zip-bomb checks validate every file."),
        ("2. Chunk", "Section-aware splitter keeps exact Page & Sec N labels intact for trustworthy citations."),
        ("3. Retrieve", "Telugu/Tenglish bridge + dense vector cosine + BM25 lexical search + topic coverage check."),
        ("4. Gate & Cite", "Low confidence replies “Please contact the office.” Matches show clickable source hovercards."),
    ]
    for i, (st, desc) in enumerate(steps):
        x = Inches(0.7 + i * 3.04)
        add_rect(s5, x, Inches(2.1), Inches(2.8), Inches(3.2), CARD_WHITE, BORDER_GRAY, rounded=True)
        add_rect(s5, x, Inches(2.1), Inches(2.8), Inches(0.65), TEAL_DARK if i % 2 == 0 else TEAL_MID)
        add_text(s5, x + Inches(0.15), Inches(2.26), Inches(2.5), Inches(0.35), st, size=18, bold=True, color=CARD_WHITE, align=PP_ALIGN.CENTER, font=FONT_SERIF)
        add_text(s5, x + Inches(0.22), Inches(3.05), Inches(2.36), Inches(1.9), desc, size=14.5, color=TEXT_MUTED, align=PP_ALIGN.CENTER)

    add_rect(s5, Inches(0.7), Inches(5.7), Inches(11.9), Inches(0.95), AMBER_BG, BORDER_GRAY, rounded=True)
    add_text(s5, Inches(1.0), Inches(5.97), Inches(11.3), Inches(0.45), "Dual-Mode AI:  Offline local engine works immediately with zero API key  ·  Optional Gemini mode switches to gemini-embedding-2 + gemini-4-hydrogen (store=False).", size=14.5, bold=True, color=AMBER, align=PP_ALIGN.CENTER)

    # SLIDE 6 — Smart Complaint Verification
    s6 = prs.slides.add_slide(blank)
    add_header(s6, "05 · Smart Accountability", "Secondary Verification for Student & Parent Complaints", 6)
    add_rect(s6, Inches(0.75), Inches(1.85), Inches(5.6), Inches(4.5), GREEN_BG, BORDER_GRAY, rounded=True)
    add_text(s6, Inches(1.1), Inches(2.18), Inches(4.9), Inches(0.5), "Genuine Complaint Path", size=22, bold=True, color=GREEN_DARK, font=FONT_SERIF)
    add_bullets(s6, Inches(1.1), Inches(2.85), Inches(4.9), Inches(3.0), [
        "Clear issue description mentioning campus facility or location",
        "Zero OTP friction — submitted immediately and anonymously",
        "Generates tracking reference code (e.g., CMP-2026-8A1F)",
        "Appears directly in Admin Portal marked “Genuine · Anonymous”",
    ], size=15, color=TEXT_DARK)

    add_rect(s6, Inches(6.95), Inches(1.85), Inches(5.6), Inches(4.5), AMBER_BG, BORDER_GRAY, rounded=True)
    add_text(s6, Inches(7.3), Inches(2.18), Inches(4.9), Inches(0.5), "Flagged / Suspicious Path", size=22, bold=True, color=AMBER, font=FONT_SERIF)
    add_bullets(s6, Inches(7.3), Inches(2.85), Inches(4.9), Inches(3.0), [
        "Detects gibberish, prank/test text, excessive caps, or abusive tone",
        "Prompts user: “Are you sure you still want to submit this?”",
        "Only if they choose to continue: asks @gmail.com + 6-digit OTP",
        "Stores masked address (j***@gmail.com) as accountability badge",
    ], size=15, color=TEXT_DARK)

    # SLIDE 7 — Architecture & Stack
    s7 = prs.slides.add_slide(blank)
    add_header(s7, "06 · Technical Architecture", "Modern, Maintainable & Easy-to-Deploy Stack", 7)
    rows = [
        ("API Framework", "FastAPI + Uvicorn + Pydantic v2 Settings + OpenAPI Swagger docs"),
        ("Database & Migrations", "SQLAlchemy 2.0 + Alembic (SQLite WAL default; swap to PostgreSQL via DATABASE_URL)"),
        ("Document Engine", "pdfplumber + pdfminer fallback, stdlib DOCX XML parser, pypdfium2 + Pillow thumbnails"),
        ("Security & Auth", "bcrypt + HS256 JWT (Admin only), magic-byte validation, path-traversal guard, CSP headers"),
        ("Frontend UI", "Responsive h-dvh layouts, Source Serif 4 Easy Read viewer, smooth CSS/JS motion & skeletons"),
    ]
    for i, (layer, stack) in enumerate(rows):
        y = Inches(1.75 + i * 0.96)
        add_rect(s7, Inches(0.75), y, Inches(3.2), Inches(0.76), TEAL_DARK, rounded=True)
        add_text(s7, Inches(0.9), y + Inches(0.22), Inches(2.9), Inches(0.35), layer, size=15, bold=True, color=CARD_WHITE, align=PP_ALIGN.CENTER)
        add_rect(s7, Inches(4.15), y, Inches(8.4), Inches(0.76), CARD_WHITE, BORDER_GRAY, rounded=True)
        add_text(s7, Inches(4.45), y + Inches(0.23), Inches(7.9), Inches(0.35), stack, size=15, color=TEXT_DARK)

    # SLIDE 8 — Traffic Bursts & Performance
    s8 = prs.slides.add_slide(blank)
    add_header(s8, "07 · Scalability & Performance", "Built to Handle Exam-Day Traffic Bursts", 8)
    stats = [
        ("226.1 req/s", "150/150 concurrent chat requests\ncompleted in 0.663s (HTTP 200)"),
        ("0.479s", "30/30 concurrent PDF thumbnail\nrequests (cold render + disk cache)"),
        ("Zero DB Locks", "Buffered in-memory metrics + SQLite\nWAL mode & 5s busy timeout"),
    ]
    for i, (big, sub) in enumerate(stats):
        x = Inches(0.75 + i * 4.05)
        add_rect(s8, x, Inches(1.9), Inches(3.75), Inches(2.15), TEAL_DARK if i == 0 else CARD_WHITE, BORDER_GRAY if i != 0 else None, rounded=True)
        add_text(s8, x + Inches(0.2), Inches(2.3), Inches(3.35), Inches(0.75), big, size=36, bold=True, color=CARD_WHITE if i == 0 else TEAL_DARK, font=FONT_SERIF, align=PP_ALIGN.CENTER)
        add_text(s8, x + Inches(0.25), Inches(3.15), Inches(3.25), Inches(0.65), sub, size=13.5, color=TEAL_SOFT if i == 0 else TEXT_MUTED, align=PP_ALIGN.CENTER)

    add_rect(s8, Inches(0.75), Inches(4.45), Inches(11.83), Inches(2.05), CARD_WHITE, BORDER_GRAY, rounded=True)
    add_text(s8, Inches(1.1), Inches(4.7), Inches(10), Inches(0.4), "Production Burst Defenses", size=19, bold=True, color=TEAL_DARK, font=FONT_SERIF)
    add_bullets(s8, Inches(1.1), Inches(5.15), Inches(11.1), Inches(1.2), [
        "256-entry LRU response cache auto-invalidates whenever staff upload, replace, or delete a circular",
        "Bounded ephemeral rate limiter (10,000 hashed buckets max) tuned for shared campus Wi-Fi NAT",
        "Scale-out ready: swap to PostgreSQL + Redis when running multiple Uvicorn workers or servers",
    ], size=14.5)

    # SLIDE 9 — Verification & Quality
    s9 = prs.slides.add_slide(blank)
    add_header(s9, "08 · Quality & Testing", "Verified End-to-End Across Security, RAG & APIs", 9)
    add_bullets(s9, Inches(0.9), Inches(1.9), Inches(11.5), Inches(4.5), [
        "Full automated pytest suite covering English, Telugu Unicode, and Tenglish retrieval accuracy",
        "Strict fallback verified for unknown topics (“Bus pass”) → “Please contact the office.”",
        "Privacy guard verified against Aadhaar, PAN, phone, email, roll-number & password payloads",
        "File upload security verified: spoofed PDF signatures, unsupported extensions, path traversal blocked",
        "Full document lifecycle verified: upload → index → chat citation → replace (v2) → updated answer → archive",
        "Complaint secondary verification verified: genuine passes anonymously; prank triggers Gmail OTP flow",
        "Alembic migrations verified cleanly through 0003_complaint_verification (head)",
    ], size=16)

    # SLIDE 10 — Deployment & Next Steps
    s10 = prs.slides.add_slide(blank)
    set_bg(s10, TEAL_DARK)
    add_rect(s10, Inches(0), Inches(0), Inches(13.333), Inches(0.12), AMBER_BG)
    add_text(s10, Inches(0.85), Inches(0.9), Inches(10), Inches(0.35), "09 · DEPLOYMENT & ROADMAP", size=12, bold=True, color=TEAL_SOFT)
    add_text(s10, Inches(0.85), Inches(1.3), Inches(11), Inches(0.8), "Ready to Launch — Next Steps", size=38, bold=True, color=CARD_WHITE, font=FONT_SERIF)
    next_items = [
        ("1. Configure .env", "Set strong STAFF_PASSWORD, 32+ char JWT_SECRET_KEY, and switch APP_ENV=production."),
        ("2. Enable Live Gmail OTP", "Add Gmail App Password credentials (SMTP_HOST, SMTP_USER, SMTP_PASSWORD) in .env."),
        ("3. Activate Gemini AI", "Upgrade google-genai>=3.8.0 and add GEMINI_API_KEY for rich Telugu/Tenglish synthesis."),
        ("4. Scale via Docker", "Deploy with docker compose, PostgreSQL, HTTPS reverse proxy, and Redis if multi-worker."),
    ]
    for i, (t, d) in enumerate(next_items):
        y = Inches(2.45 + i * 1.0)
        add_rect(s10, Inches(0.85), y, Inches(11.6), Inches(0.8), TEAL_MID, rounded=True)
        add_text(s10, Inches(1.15), y + Inches(0.21), Inches(3.2), Inches(0.4), t, size=17, bold=True, color=AMBER_BG, font=FONT_SERIF)
        add_text(s10, Inches(4.5), y + Inches(0.22), Inches(7.7), Inches(0.4), d, size=15, color=CARD_WHITE)
    add_text(s10, Inches(0.85), Inches(6.75), Inches(11), Inches(0.4), "Thank you  ·  Raghu Campus Assistant  ·  http://127.0.0.1:8000", size=14, color=TEAL_SOFT)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    return output_path


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "Raghu_Campus_Assistant_Presentation.pptx"
    saved = build_deck(out)
    print(f"Generated presentation: {saved}")
