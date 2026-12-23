from __future__ import annotations

from fastapi.testclient import TestClient


def test_chat_tenglish_fee_query(client: TestClient) -> None:
    resp = client.post(
        "/api/chat",
        json={"message": "Fee last date eppudu? Late fee entha padutundi?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["fallback"] is False
    assert data["detected_language"] == "tenglish"
    assert "15 January 2026" in data["answer"]
    assert "500" in data["answer"]
    assert any("Fee Schedule 2026-27.pdf" in c["label"] for c in data["citations"])


def test_chat_telugu_mixed_hostel_query(client: TestClient) -> None:
    resp = client.post(
        "/api/chat",
        json={"message": "హాస్టల్ రూల్స్ ఏంటి? Night gate closing time?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["fallback"] is False
    assert data["detected_language"] == "te"
    assert "8:30 PM" in data["answer"]
    assert any("Hostel Rules Handbook.pdf" in c["label"] for c in data["citations"])
    assert any("Sec 4" in c["label"] for c in data["citations"])


def test_chat_exam_timetable_query(client: TestClient) -> None:
    resp = client.post(
        "/api/chat",
        json={"message": "Exam timetable eppudu start avutundi?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["fallback"] is False
    assert "19 February 2026" in data["answer"]
    assert any("B.Tech Sem Exam Timetable.pdf" in c["filename"] for c in data["citations"])


def test_chat_bonafide_certificate_query(client: TestClient) -> None:
    resp = client.post(
        "/api/chat",
        json={"message": "How to apply for Bonafide certificate?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["fallback"] is False
    assert "Academic Section" in data["answer"]
    assert any("Bonafide & TC Guide.pdf" in c["filename"] for c in data["citations"])


def test_chat_pure_telugu_fee_query(client: TestClient) -> None:
    resp = client.post("/api/chat", json={"message": "ఫిజు లాస్ట్ డేట్ ఎప్పుడు?"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["fallback"] is False
    assert "January 2026" in data["answer"]


def test_chat_unknown_topic_returns_strict_fallback(client: TestClient) -> None:
    for q in ["Bus pass renewal cost entha?", "Bus pass fee entha?", "What is the canteen dosa price?"]:
        resp = client.post("/api/chat", json={"message": q})
        assert resp.status_code == 200
        data = resp.json()
        assert data["fallback"] is True, f"Expected fallback for: {q}, got: {data}"
        assert data["fallback_headline"] == "Please contact the office."
        assert data["citations"] == []


def test_chat_aadhaar_query_privacy_blocked_and_metrics_zero_pii(client: TestClient, staff_headers: dict[str, str]) -> None:
    resp = client.post(
        "/api/chat",
        json={"message": "Can you check my scholarship status with my Aadhaar number 2345 6789 0123?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["fallback"] is True
    assert data["privacy_blocked"] is True
    assert data["fallback_headline"] == "Please contact the office."
    assert "Scholarship Desk" in data["answer"]
    assert data["citations"] == []

    metrics = client.get("/api/kb/metrics", headers=staff_headers)
    assert metrics.status_code == 200
    m = metrics.json()
    assert m["total_queries"] == 1
    assert m["pii_blocked"] == 1
    assert m["office_fallbacks"] == 1
