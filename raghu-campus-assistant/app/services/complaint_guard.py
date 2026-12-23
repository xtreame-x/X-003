from __future__ import annotations

import re
from dataclasses import dataclass

_ALPHA_WORD_RE = re.compile(r"[A-Za-z\u0C00-\u0C7F]{2,}")
_REPEATED_CHAR_RE = re.compile(r"(.)\1{4,}")
_EXCESS_PUNCT_RE = re.compile(r"[!?.,]{4,}")
_KEYBOARD_MASH_RE = re.compile(r"\b(?:asdf|qwer|zxcv|hjkl|jkjk|abab|blah|test+|dummy|fake|prank|timepass|tp)\b", re.IGNORECASE)
_PROFANITY_OR_SPAM_RE = re.compile(
    r"\b(?:idiot|stupid|dumb|shut up|nonsense|loser|hate you|sucks|garbage|trash|wtf|stfu|fuck|shit|bitch|asshole|spam)\b",
    re.IGNORECASE,
)
_CAMPUS_ISSUE_HINTS = {
    "water", "wifi", "wi-fi", "internet", "room", "hostel", "mess", "food", "bus", "transport",
    "fee", "fees", "receipt", "counter", "exam", "timetable", "hall", "ticket", "lab", "library",
    "book", "books", "fan", "light", "ac", "power", "electricity", "toilet", "washroom", "bathroom",
    "clean", "dirty", "broken", "leak", "leaking", "noise", "timing", "timings", "delay", "late",
    "missing", "issue", "problem", "repair", "not", "working", "slow", "blocked", "damaged", "cold",
    "hot", "crowded", "seat", "seats", "bench", "projector", "board", "door", "window", "locker",
    "certificate", "bonafide", "tc", "id", "card", "canteen", "parking", "gate", "warden", "staff",
    "faculty", "class", "classroom", "corridor", "floor", "block", "route", "stop", "cooler",
}


@dataclass(frozen=True)
class GenuinenessResult:
    is_genuine: bool
    reason: str | None = None
    risk_score: float = 0.0


def assess_complaint_genuineness(subject: str, description: str) -> GenuinenessResult:
    """Heuristically classify whether a complaint looks genuine or needs Gmail OTP confirmation."""
    subj = (subject or "").strip()
    desc = (description or "").strip()
    combined = f"{subj} {desc}"
    words = _ALPHA_WORD_RE.findall(combined)
    lower_words = {w.lower() for w in words}

    risk = 0.0
    reasons: list[str] = []

    if len(desc) < 25 or len(words) < 6:
        risk += 0.55
        reasons.append("very short or lacks enough detail")

    if len(lower_words) <= 3 and len(words) >= 4:
        risk += 0.55
        reasons.append("repetitive wording")

    if _REPEATED_CHAR_RE.search(combined):
        risk += 0.65
        reasons.append("repeated random characters")

    if _EXCESS_PUNCT_RE.search(combined):
        risk += 0.3
        reasons.append("excessive punctuation")

    if _KEYBOARD_MASH_RE.search(combined):
        risk += 0.7
        reasons.append("looks like a test or prank message")

    if _PROFANITY_OR_SPAM_RE.search(combined):
        risk += 0.8
        reasons.append("contains disrespectful or non-constructive wording")

    # Excessive ALL-CAPS shouting
    letters = [ch for ch in combined if ch.isalpha()]
    if len(letters) >= 12:
        upper_ratio = sum(1 for ch in letters if ch.isupper()) / len(letters)
        if upper_ratio > 0.78:
            risk += 0.35
            reasons.append("written mostly in capital letters")

    # Check if at least one concrete campus/problem term appears
    if not (lower_words & _CAMPUS_ISSUE_HINTS):
        risk += 0.45
        reasons.append("no clear campus issue or location mentioned")

    # Vowel-less gibberish token ratio (only checks ASCII tokens)
    ascii_long = [w.lower() for w in words if w.isascii() and len(w) >= 5]
    if ascii_long:
        weird = sum(1 for w in ascii_long if not any(v in w for v in "aeiouy"))
        if weird / len(ascii_long) >= 0.4:
            risk += 0.6
            reasons.append("unreadable text detected")

    if risk >= 0.5:
        return GenuinenessResult(
            is_genuine=False,
            reason="; ".join(reasons[:2]) or "looks unclear or incomplete",
            risk_score=round(min(1.0, risk), 2),
        )
    return GenuinenessResult(is_genuine=True, reason=None, risk_score=round(risk, 2))
