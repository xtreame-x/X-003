from __future__ import annotations

import hashlib
import io
import re
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import bcrypt
import jwt

from app.config import Settings

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
ALLOWED_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain; charset=utf-8",
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._&() -]+")


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if len(raw) > 72:
        raise ValueError("Password must be 72 bytes or fewer for bcrypt.")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(subject: str, role: str, settings: Settings) -> tuple[str, int]:
    expires_seconds = settings.jwt_expire_minutes * 60
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_seconds)).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_seconds


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    return jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "exp", "iat"]},
    )


def sanitize_filename(filename: str) -> str:
    if not filename:
        raise ValueError("Filename cannot be empty.")
    # Strip any directory components (both POSIX and Windows separators)
    base = filename.replace("\\", "/").split("/")[-1]
    base = base.replace("\x00", "").strip()
    if not base or base in {".", ".."}:
        raise ValueError("Invalid filename.")

    ext = Path(base).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise ValueError(f"Unsupported file type '{ext or 'none'}'. Allowed types: {allowed}.")

    stem = Path(base).stem
    stem = _SAFE_FILENAME_RE.sub("_", stem).strip(" ._")
    if not stem:
        stem = "circular"
    stem = stem[:160]
    return f"{stem}{ext}"


def validate_file_content(filename: str, data: bytes, max_bytes: int) -> tuple[str, str, str]:
    """Validate uploaded circular bytes and return (safe_filename, content_type, sha256)."""
    safe_name = sanitize_filename(filename)
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"File exceeds the maximum allowed size of {limit_mb} MB.")

    ext = Path(safe_name).suffix.lower()
    if ext == ".pdf":
        # Some PDFs have minor leading whitespace before %PDF-
        if b"%PDF-" not in data[:1024]:
            raise ValueError("Invalid PDF file signature.")
    elif ext == ".docx":
        if not data.startswith(b"PK\x03\x04"):
            raise ValueError("Invalid DOCX file signature.")
        try:
            with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
                names = set(zf.namelist())
                if "word/document.xml" not in names:
                    raise ValueError("DOCX archive is missing word/document.xml.")
                # Zip bomb guard: cap uncompressed text XML size
                info = zf.getinfo("word/document.xml")
                if info.file_size > 25 * 1024 * 1024:
                    raise ValueError("DOCX content XML exceeds safe processing limit.")
        except zipfile.BadZipFile as exc:
            raise ValueError("Corrupted DOCX archive.") from exc
    elif ext == ".txt":
        if b"\x00" in data[:4096]:
            raise ValueError("Text file appears to contain binary data.")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Text file must be valid UTF-8.") from exc

    digest = hashlib.sha256(data).hexdigest()
    return safe_name, ALLOWED_CONTENT_TYPES[ext], digest


def resolve_safe_storage_path(storage_dir: Path, relative_or_absolute: str | Path) -> Path:
    """Resolve a document path and verify it stays strictly inside storage_dir."""
    root = storage_dir.resolve()
    candidate = Path(relative_or_absolute)
    if not candidate.is_absolute():
        resolved = (root / candidate).resolve()
    else:
        resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("Attempted path traversal outside document storage.") from exc
    return resolved
