# Raghu Campus Assistant — Backend & Integrated Web App

Production-ready FastAPI backend for **Raghu Institute of Science & Technology**: a 24/7 bilingual (English + Telugu + mixed Tenglish) zero-PII student helpdesk and staff document manager grounded strictly in official college circulars.

## Architecture Overview

- **Framework:** FastAPI + SQLAlchemy 2.0 + Alembic migrations + Pydantic v2 Settings
- **Database:** SQLite (WAL mode, zero setup) by default — swap to PostgreSQL via `DATABASE_URL`
- **Document Ingestion:** Real PDF (`pdfplumber` + `pdfminer` fallback), DOCX (stdlib XML parser for paragraphs & tables), and TXT extraction with magic-byte verification, size cap, SHA-256 checksums, path-traversal protection, and version history
- **Retrieval & Grounding (Dual-Mode):**
  - **Local (default, offline, zero API key):** Bilingual English + Telugu Unicode + Tenglish concept bridging, dense L2-normalized feature-hashed embeddings (`numpy` cosine similarity), BM25 lexical scoring, and strict topic-coverage gating
  - **Gemini (optional):** Set `EMBEDDING_PROVIDER=gemini`, `GENERATOR_PROVIDER=gemini`, and `GEMINI_API_KEY` (with `google-genai>=3.8.0`) to use `gemini-embedding-2` and `gemini-4-hydrogen` via `interactions.create(..., store=False)`
- **Strict Grounding Fallback:** Unlisted topics and personal-record requests always return `"Please contact the office."` with zero fabricated policies
- **Zero-PII / DPDP Privacy Posture:**
  - Students **never** log in or create accounts
  - Active Aadhaar (12-digit), PAN, phone, email, roll-number, and password/personal-record guard blocks sensitive inputs *before* embedding or LLM calls
  - Raw student queries, IP addresses, and identifiers are never stored in the database or written to logs (only anonymous daily aggregate counters in `daily_query_metrics`)
- **Staff Auth:** bcrypt password hashing + HS256 JWT (`PyJWT`) protects all upload, replace, delete, re-index, and metrics endpoints

## Quick Start

```powershell
cd raghu-campus-assistant
Copy-Item .env.example .env
python run.py
```

Open in your browser:
- **Student Chatbot (Adaptive Desktop/Mobile):** http://127.0.0.1:8000/app/student-chat-desktop/index.html
- **Circulars Library (PDF Front-Page Gallery & Preview):** http://127.0.0.1:8000/app/circular-library/index.html
- **Staff Document Manager (Adaptive Desktop/Mobile):** http://127.0.0.1:8000/app/staff-docs-desktop/index.html
- **Interactive OpenAPI Docs:** http://127.0.0.1:8000/api/docs

Default local development staff credentials (configured in `.env`):
- **Username:** `admin`
- **Password:** `ChangeMe-RaghuStaff-2026!`

> **Production note:** Before setting `APP_ENV=production`, you must set a strong `STAFF_PASSWORD` and a 32+ character `JWT_SECRET_KEY` in `.env` — startup validates both and refuses unsafe defaults.

## API Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Liveness check |
| `GET` | `/api/health/ready` | Public | Readiness check (DB + storage) |
| `GET` | `/api/kb/health` | Public | Knowledge base health, chunk count, sync timestamp |
| `POST` | `/api/chat` | Public (rate-limited) | Anonymous bilingual Q&A with strict citations & PII guard |
| `GET` | `/api/documents/public` | Public | Active indexed official circulars for students |
| `GET` | `/api/documents/{id}/file` | Public | Download/view an official circular PDF/DOCX/TXT |
| `POST` | `/api/auth/login` | Public (rate-limited) | Staff login returning Bearer JWT |
| `GET` | `/api/auth/me` | Staff JWT | Current staff profile |
| `GET` | `/api/documents` | Staff JWT | List/search/filter all circulars + sync status |
| `GET` | `/api/documents/{id}` | Staff JWT | Circular metadata and full version history |
| `POST` | `/api/documents/upload` | Staff JWT | Upload new circular and queue background indexing |
| `POST` | `/api/documents/{id}/replace` | Staff JWT | Replace circular (increments version & re-indexes) |
| `POST` | `/api/documents/{id}/reindex` | Staff JWT | Queue manual re-index of one circular |
| `POST` | `/api/kb/reindex-all` | Staff JWT | Queue full knowledge base re-index |
| `DELETE` | `/api/documents/{id}` | Staff JWT | Archive (or `?hard=true` permanently delete) circular |
| `GET` | `/api/kb/metrics` | Staff JWT | Zero-PII daily aggregate query counts |

## Database Migrations (Alembic)

```powershell
alembic upgrade head
```

## Running Automated Tests

```powershell
pytest
```

Tests run against an isolated temporary SQLite database and temporary storage directory and cover privacy blocking, PDF/DOCX parsing, magic-byte validation, multilingual RAG retrieval & fallback, staff auth, document lifecycle (upload → replace → re-index → updated chat answer → archive/delete), and path-traversal guards.

## Docker Deployment

```powershell
docker compose up --build -d
```
