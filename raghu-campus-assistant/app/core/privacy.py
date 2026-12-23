from __future__ import annotations

import re
from dataclasses import dataclass

# Verhoeff tables for Aadhaar checksum validation (avoids false positives on unrelated numbers
# while catching real 12-digit Aadhaar numbers reliably).
_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)

_AADHAAR_CANDIDATE_RE = re.compile(r"\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b")
_GENERIC_12_DIGIT_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b")
_ROLL_NUMBER_VALUE_RE = re.compile(r"\b\d{2}[A-Z0-9]{2}[15][A-Z]\d{2}[A-Z0-9]{2}\b", re.IGNORECASE)

_PERSONAL_INTENT_PATTERNS = (
    # Aadhaar / Aadhar (English word boundary; Telugu substring because virama isn't \w in Python re)
    (re.compile(r"\b(?:aadhaar|aadhar|uidai)\b", re.IGNORECASE), "aadhaar"),
    # Passwords / OTP / credentials
    (re.compile(r"\b(?:password|passcode|otp|pin number|portal login|my login)\b", re.IGNORECASE), "credentials"),
    # Personal records / scholarship status / individual grades
    (
        re.compile(
            r"\b(?:my scholarship status|check my scholarship|scholarship status with|"
            r"my attendance|my marks|my result|my cgpa|my sgpa|my fee balance|my due|"
            r"personal record|individual status|roll number|hall ticket number|hallticket number|"
            r"registration number|reg no|pan card|pan number|bank account|ifsc)\b",
            re.IGNORECASE,
        ),
        "personal_record",
    ),
)

_TELUGU_BLOCKED_TERMS: tuple[tuple[str, str], ...] = (
    ("ఆధార్", "aadhaar"),
    ("పాస్‌వర్డ్", "credentials"),
    ("పాస్వర్డ్", "credentials"),
    ("ఓటీపీ", "credentials"),
    ("రోల్ నంబర్", "personal_record"),
)


@dataclass(frozen=True)
class PrivacyCheckResult:
    blocked: bool
    reason: str | None = None
    is_scholarship_intent: bool = False


def is_valid_verhoeff(digits: str) -> bool:
    if not digits.isdigit():
        return False
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def check_query_privacy(query: str) -> PrivacyCheckResult:
    """Detect PII payloads or personal-record requests that must never be processed."""
    text = query or ""
    is_scholarship = (
        bool(re.search(r"\bscholarship\b", text, re.IGNORECASE))
        or "స్కాలర్‌షిప్" in text
        or "స్కాలర్షిప్" in text
    )

    # Pattern checks for actual identifier values
    for m in _AADHAAR_CANDIDATE_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if len(digits) == 12:
            # Block any 12-digit Aadhaar-shaped value regardless of checksum so fake test IDs are also refused
            return PrivacyCheckResult(blocked=True, reason="aadhaar_number", is_scholarship_intent=is_scholarship)

    if _GENERIC_12_DIGIT_RE.search(text) and re.search(r"(aadhaar|aadhar|uid|number|id|ఆధార్)", text, re.IGNORECASE):
        return PrivacyCheckResult(blocked=True, reason="aadhaar_number", is_scholarship_intent=is_scholarship)

    if _PAN_RE.search(text):
        return PrivacyCheckResult(blocked=True, reason="pan_number", is_scholarship_intent=is_scholarship)

    if _EMAIL_RE.search(text):
        return PrivacyCheckResult(blocked=True, reason="email_address", is_scholarship_intent=is_scholarship)

    if _PHONE_RE.search(text):
        return PrivacyCheckResult(blocked=True, reason="phone_number", is_scholarship_intent=is_scholarship)

    if _ROLL_NUMBER_VALUE_RE.search(text):
        return PrivacyCheckResult(blocked=True, reason="roll_number", is_scholarship_intent=is_scholarship)

    for pattern, reason in _PERSONAL_INTENT_PATTERNS:
        if pattern.search(text):
            return PrivacyCheckResult(blocked=True, reason=reason, is_scholarship_intent=is_scholarship)

    for term, reason in _TELUGU_BLOCKED_TERMS:
        if term in text:
            return PrivacyCheckResult(blocked=True, reason=reason, is_scholarship_intent=is_scholarship)

    return PrivacyCheckResult(blocked=False)


def redact_pii(text: str) -> str:
    """Best-effort redaction for logs and error messages (defense in depth)."""
    if not text:
        return ""
    out = _AADHAAR_CANDIDATE_RE.sub("[REDACTED-AADHAAR]", text)
    out = _GENERIC_12_DIGIT_RE.sub("[REDACTED-12DIGIT]", out)
    out = _PAN_RE.sub("[REDACTED-PAN]", out)
    out = _EMAIL_RE.sub("[REDACTED-EMAIL]", out)
    out = _PHONE_RE.sub("[REDACTED-PHONE]", out)
    out = _ROLL_NUMBER_VALUE_RE.sub("[REDACTED-ROLLNO]", out)
    return out
