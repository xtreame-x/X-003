from __future__ import annotations

import pytest

from app.core.privacy import check_query_privacy, redact_pii


@pytest.mark.parametrize(
    "query",
    [
        "My Aadhaar number is 2345 6789 0123",
        "Check my scholarship status with my Aadhaar number?",
        "aadhar status check please",
        "ఆధార్ నంబర్ తో స్కాలర్షిప్ చెక్ చేయండి",
        "Here is my password secret123",
        "My phone is 9876543210",
        "Email me at student@raghu.edu.in",
        "My PAN is ABCDE1234F",
        "My roll number is 22981A0501",
        "Check my attendance please",
    ],
)
def test_privacy_guard_blocks_pii_and_personal_queries(query: str) -> None:
    result = check_query_privacy(query)
    assert result.blocked is True, f"Expected privacy block for: {query}"


@pytest.mark.parametrize(
    "query",
    [
        "Fee last date eppudu? Late fee entha padutundi?",
        "హాస్టల్ రూల్స్ ఏంటి? Night gate closing time?",
        "Exam timetable eppudu start avutundi?",
        "How to apply for Bonafide certificate?",
        "Bus pass renewal cost entha?",
    ],
)
def test_privacy_guard_allows_general_policy_queries(query: str) -> None:
    result = check_query_privacy(query)
    assert result.blocked is False, f"Did not expect block for: {query}"


def test_redact_pii_masks_sensitive_tokens() -> None:
    sample = "Contact 9876543210 or alice@example.com with 2345 6789 0123 and ABCDE1234F"
    redacted = redact_pii(sample)
    assert "9876543210" not in redacted
    assert "alice@example.com" not in redacted
    assert "2345 6789 0123" not in redacted
    assert "ABCDE1234F" not in redacted
