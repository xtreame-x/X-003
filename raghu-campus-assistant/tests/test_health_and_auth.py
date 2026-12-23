from __future__ import annotations

from fastapi.testclient import TestClient

from app.seed.seed_data import SAMPLE_CIRCULARS


def test_health_and_readiness_endpoints(client: TestClient) -> None:
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"
    assert h.headers["x-content-type-options"] == "nosniff"
    assert h.headers["x-privacy-policy"] == "zero-pii-no-query-retention"

    r = client.get("/api/health/ready")
    assert r.status_code == 200
    assert r.json()["status"] == "ready"


def test_kb_health_and_public_documents_seeded(client: TestClient) -> None:
    expected = len(SAMPLE_CIRCULARS)
    kb = client.get("/api/kb/health")
    assert kb.status_code == 200
    data = kb.json()
    assert data["status"] == "live"
    assert data["indexed_documents"] == expected
    assert data["total_chunks"] >= expected

    pub = client.get("/api/documents/public")
    assert pub.status_code == 200
    assert pub.json()["total"] == expected


def test_login_invalid_credentials_and_me(client: TestClient, staff_headers: dict[str, str]) -> None:
    bad = client.post("/api/auth/login", json={"username": "teststaff", "password": "wrong"})
    assert bad.status_code == 401

    me = client.get("/api/auth/me", headers=staff_headers)
    assert me.status_code == 200
    assert me.json()["username"] == "teststaff"
    assert me.json()["role"] == "admin"


def test_frontend_pages_served(client: TestClient) -> None:
    root = client.get("/", follow_redirects=False)
    assert root.status_code in (302, 307)
    for path in (
        "/app/student-chat-desktop/index.html",
        "/app/student-chat-mobile/index.html",
        "/app/circular-library/index.html",
        "/app/notices/index.html",
        "/app/staff-docs-desktop/index.html",
        "/app/staff-docs-mobile/index.html",
        "/app/assets/motion.css",
        "/app/assets/motion.js",
        "/app/assets/widgets.js",
    ):
        res = client.get(path)
        assert res.status_code == 200, path
