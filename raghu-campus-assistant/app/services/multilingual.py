from __future__ import annotations

import re
from typing import Literal

_TELUGU_CHAR_RE = re.compile(r"[\u0C00-\u0C7F]")
_TOKEN_RE = re.compile(r"[\w\u0C00-\u0C7F]+", re.UNICODE)

# Domain-specific English / Telugu / Tenglish semantic bridge.
# Note: Only true synonyms/translations are mapped so unrelated topics
# (e.g., "bus pass", "canteen", "placements") never collide with fee/hostel circulars.
TELUGU_TENGLISH_MAP: dict[str, list[str]] = {
    # Fees
    "ఫిజు": ["fee", "tuition", "payment"],
    "ఫీజు": ["fee", "tuition", "payment"],
    "ఫీజులు": ["fees", "tuition", "payment"],
    "ఫైన్": ["fine", "late"],
    "జరిమానా": ["fine", "late"],
    "feezu": ["fee", "tuition"],
    "feesu": ["fee", "tuition"],
    "tuition": ["tuition", "fee"],
    "late": ["late", "fine"],
    "fine": ["fine", "late"],
    # Exams & Timetable
    "పరీక్ష": ["exam", "examination"],
    "పరీక్షలు": ["exams", "examination", "timetable"],
    "టైమ్ టేబుల్": ["timetable", "schedule"],
    "టైమ్టేబుల్": ["timetable", "schedule"],
    "సెమిస్టర్": ["semester", "sem"],
    "sem": ["semester", "sem"],
    "mid": ["midterm", "internal"],
    "lab": ["laboratory", "practical"],
    "labs": ["laboratory", "practical"],
    "hallticket": ["hall", "ticket"],
    "supp": ["supplementary"],
    "supply": ["supplementary"],
    # Certificates
    "బోనఫైడ్": ["bonafide", "certificate"],
    "సర్టిఫికెట్": ["certificate", "bonafide"],
    "ధృవీకరణ": ["certificate", "bonafide"],
    "టీసీ": ["tc", "transfer", "certificate"],
    "tc": ["tc", "transfer", "certificate"],
    "nodues": ["no", "dues", "clearance"],
    # Hostel
    "హాస్టల్": ["hostel", "residence"],
    "రూల్స్": ["rules", "handbook"],
    "నియమాలు": ["rules", "handbook"],
    "కర్ఫ్యూ": ["curfew", "gate", "closing"],
    "గేట్": ["gate", "closing", "night"],
    "మెస్": ["mess", "dining", "food", "breakfast", "lunch", "dinner"],
    "ఔటింగ్": ["outing", "pass", "warden"],
    "వార్డెన్": ["warden", "outing"],
    # Common dates / amounts / question words
    "లాస్ట్": ["last", "due", "deadline"],
    "డేట్": ["date", "due", "deadline"],
    "తేదీ": ["date", "due", "deadline"],
    "సమయం": ["time", "timing", "hours"],
    "ఎప్పుడు": ["when", "date", "due", "start"],
    "ఎంత": ["how", "much", "amount"],
    "ఏంటి": ["what"],
    "ఎలా": ["how", "procedure"],
    "దరఖాస్తు": ["apply", "request", "submit"],
    "చెల్లించాలి": ["pay", "payment"],
    "కట్టాలి": ["pay", "payment"],
    "eppudu": ["when", "date"],
    "entha": ["how", "much", "amount"],
    "ela": ["how", "procedure"],
    "enti": ["what"],
    "cheyali": ["do", "apply", "submit"],
    "kattali": ["pay", "payment"],
    "padutundi": ["applies", "penalty"],
    "avutundi": ["start", "begin"],
    "start": ["begin", "start"],
    "closing": ["closes", "closing", "gate"],
    "timing": ["timing", "timings", "hours", "time"],
    "timings": ["timing", "timings", "hours", "time"],
    "deadline": ["due", "last", "closes", "until"],
}

TENGLISH_MARKERS = {
    "eppudu",
    "entha",
    "ela",
    "enti",
    "cheyali",
    "kattali",
    "padutundi",
    "avutundi",
    "undhi",
    "undi",
    "ekkad",
    "ekkada",
    "cheppu",
    "cheppandi",
    "naku",
    "naaku",
    "gurinchi",
    "kosam",
    "feezu",
    "feesu",
}

STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "to", "of", "in",
    "on", "at", "for", "from", "with", "by", "about", "as", "into", "and", "or",
    "but", "if", "then", "that", "this", "these", "those", "it", "its", "my",
    "your", "our", "we", "you", "i", "me", "can", "could", "will", "would",
    "should", "do", "does", "did", "what", "when", "where", "how", "who", "which",
    "why", "tell", "give", "please", "pls", "much", "many", "any", "all",
    # Translated Tenglish/Telugu filler markers (don't count as domain topic anchors!)
    "eppudu", "entha", "ela", "enti", "cheyali", "kattali", "padutundi",
    "avutundi", "undhi", "undi", "ekkada", "cheppu", "cheppandi", "gurinchi",
    "kosam", "ఎప్పుడు", "ఎంత", "ఏంటి", "ఎలా", "ఉంది", "ఉంటాయి", "applies",
    "procedure", "amount", "begin", "start",
}

# High-value generic words that occur across many docs (lower topic specificity)
GENERIC_CAMPUS_WORDS = {
    "college", "student", "students", "institute", "raghu", "official",
    "circular", "office", "date", "time", "hours", "pay", "payment", "last",
    "due", "fine", "cost", "price", "days", "working", "form", "submit",
    "request", "apply", "required", "must", "section", "page", "rule",
}


def detect_language(text: str) -> Literal["en", "te", "tenglish"]:
    if _TELUGU_CHAR_RE.search(text):
        return "te"
    tokens = {t.lower() for t in _TOKEN_RE.findall(text)}
    if tokens & TENGLISH_MARKERS:
        return "tenglish"
    return "en"


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text or "") if len(t) > 1 or t.lower() in {"i", "b"}]


def normalize_and_expand(text: str) -> str:
    """Normalize text and append canonical English concepts for Telugu/Tenglish terms."""
    if not text:
        return ""
    lowered = text.lower()
    # Handle multi-word Telugu phrases first
    expansions: list[str] = []
    for phrase, mapped in TELUGU_TENGLISH_MAP.items():
        if " " in phrase and phrase in lowered:
            expansions.extend(mapped)

    raw_tokens = tokenize(lowered)
    for tok in raw_tokens:
        mapped = TELUGU_TENGLISH_MAP.get(tok)
        if mapped:
            expansions.extend(mapped)

    combined = " ".join(raw_tokens + expansions)
    return combined.strip()


def extract_topic_tokens(text: str) -> tuple[list[str], list[str]]:
    """Return (all_content_tokens, specific_topic_tokens) after Telugu/Tenglish bridging.

    `specific_topic_tokens` filters out ultra-generic words (like 'cost', 'date', 'fee'
    only when checking unknown compound phrases) so unrelated queries such as
    'Bus pass renewal cost entha?' are accurately rejected instead of matching Fee Schedule.
    """
    expanded = normalize_and_expand(text)
    raw = tokenize(expanded)
    seen: set[str] = set()
    content: list[str] = []
    specific: list[str] = []

    for tok in raw:
        if tok in STOP_WORDS or tok.isdigit() or len(tok) < 2:
            continue
        if tok in seen:
            continue
        seen.add(tok)
        content.append(tok)
        if tok not in GENERIC_CAMPUS_WORDS:
            specific.append(tok)

    return content, specific


def detect_query_only_unknown_tokens(query: str) -> list[str]:
    """Extract normalized non-stopword tokens directly from the user's query (without synonyms)."""
    out: list[str] = []
    seen: set[str] = set()
    for tok in tokenize(query.lower()):
        if tok in STOP_WORDS or tok.isdigit() or len(tok) < 2:
            continue
        # Map Telugu/Tenglish tokens to their canonical English equivalent for coverage checking
        if tok in TELUGU_TENGLISH_MAP:
            canon = TELUGU_TENGLISH_MAP[tok][0]
            if canon in STOP_WORDS or canon in seen:
                continue
            seen.add(canon)
            out.append(canon)
        else:
            if tok not in seen:
                seen.add(tok)
                out.append(tok)
    return out
