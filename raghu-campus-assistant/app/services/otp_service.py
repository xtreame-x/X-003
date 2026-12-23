from __future__ import annotations

import hashlib
import logging
import re
import secrets
import smtplib
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import jwt

from app.config import Settings

logger = logging.getLogger(__name__)

_GMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@gmail\.com$", re.IGNORECASE)


def normalize_gmail(email: str) -> str:
    cleaned = (email or "").strip().lower()
    if not _GMAIL_RE.match(cleaned):
        raise ValueError("Please enter a valid @gmail.com address.")
    return cleaned


def mask_email(email: str) -> str:
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked = local[0] + "***"
    else:
        masked = local[0] + "***" + local[-1]
    return f"{masked}@{domain}"


@dataclass
class _OTPRecord:
    otp_hash: str
    salt: str
    expires_at: float
    attempts: int = 0


class ComplaintOTPService:
    """Issues, emails (via Gmail SMTP when configured), and verifies 6-digit OTPs."""

    def __init__(self, ttl_seconds: int = 600, max_attempts: int = 5) -> None:
        self._lock = threading.Lock()
        self._records: dict[str, _OTPRecord] = {}
        self._ttl = ttl_seconds
        self._max_attempts = max_attempts

    @staticmethod
    def _hash_otp(email: str, otp: str, salt: str) -> str:
        return hashlib.sha256(f"{salt}:{email}:{otp}".encode("utf-8")).hexdigest()

    def request_otp(self, email: str, settings: Settings) -> tuple[str, str | None]:
        """Generate and send a 6-digit OTP.

        Returns (delivery_mode, dev_otp_preview). `dev_otp_preview` is ONLY returned
        in development/testing when SMTP credentials are not configured.
        """
        norm_email = normalize_gmail(email)
        otp = f"{secrets.randbelow(900000) + 100000}"
        salt = secrets.token_hex(8)
        rec = _OTPRecord(
            otp_hash=self._hash_otp(norm_email, otp, salt),
            salt=salt,
            expires_at=time.monotonic() + self._ttl,
            attempts=0,
        )
        with self._lock:
            now = time.monotonic()
            expired = [k for k, v in self._records.items() if v.expires_at < now]
            for k in expired:
                del self._records[k]
            self._records[norm_email] = rec

        if settings.smtp_host and settings.smtp_user and settings.smtp_password:
            try:
                self._send_smtp_email(norm_email, otp, settings)
                return "smtp", None
            except Exception as exc:
                logger.warning("SMTP OTP send failed (%s).", type(exc).__name__)
                if settings.app_env == "production":
                    raise RuntimeError("Could not send verification email right now. Please try again.") from exc
                return "dev_preview", otp

        if settings.app_env == "production":
            raise RuntimeError("Gmail SMTP is not configured on this server.")
        logger.info("DEV MODE OTP generated for %s (SMTP not configured).", mask_email(norm_email))
        return "dev_preview", otp

    def _send_smtp_email(self, to_email: str, otp: str, settings: Settings) -> None:
        msg = EmailMessage()
        msg["Subject"] = "Raghu Campus Assistant — Complaint Verification OTP"
        msg["From"] = settings.smtp_from or settings.smtp_user
        msg["To"] = to_email
        msg.set_content(
            f"Your verification OTP to submit a flagged complaint to Raghu Campus Assistant is:\n\n"
            f"    {otp}\n\n"
            f"This code expires in {self._ttl // 60} minutes. If you did not request this, please ignore this email."
        )
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.starttls()
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)

    def verify_otp_and_issue_token(self, email: str, otp: str, settings: Settings) -> str:
        norm_email = normalize_gmail(email)
        code = (otp or "").strip()
        with self._lock:
            rec = self._records.get(norm_email)
            if rec is None:
                raise ValueError("No OTP requested for this Gmail address or it expired.")
            if time.monotonic() > rec.expires_at:
                del self._records[norm_email]
                raise ValueError("OTP has expired. Please request a new code.")
            if rec.attempts >= self._max_attempts:
                del self._records[norm_email]
                raise ValueError("Too many incorrect OTP attempts. Please request a new code.")
            expected = self._hash_otp(norm_email, code, rec.salt)
            if not secrets.compare_digest(expected, rec.otp_hash):
                rec.attempts += 1
                raise ValueError("Incorrect OTP code. Please check and try again.")
            del self._records[norm_email]

        now = datetime.now(timezone.utc)
        payload = {
            "purpose": "complaint_verify",
            "email_masked": mask_email(norm_email),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=self._ttl)).timestamp()),
        }
        return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

    @staticmethod
    def verify_complaint_token(token: str, settings: Settings) -> str:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["purpose", "email_masked", "exp"]},
        )
        if payload.get("purpose") != "complaint_verify":
            raise ValueError("Invalid verification token purpose.")
        return str(payload["email_masked"])
