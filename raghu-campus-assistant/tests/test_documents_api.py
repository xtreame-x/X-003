from __future__ import annotations

from fastapi.testclient import TestClient

from app.seed.pdf_builder import build_simple_pdf
from app.seed.seed_data import SAMPLE_CIRCULARS


def test_staff_endpoints_require_auth(client: TestClient) -> None:
    assert client.get("/api/documents").status_code == 401
    assert client.post("/api/kb/reindex-all").status_code == 401
    assert client.get("/api/kb/metrics").status_code == 401


def test_upload_replace_chat_update_and_delete_lifecycle(
    client: TestClient,
    staff_headers: dict[str, str],
) -> None:
    # 1. Before uploading Bus Pass circular, chatbot must refuse
    before = client.post("/api/chat", json={"message": "Bus pass renewal cost entha?"})
    assert before.json()["fallback"] is True

    # 2. Upload real Bus Pass PDF circular as staff
    pdf_v1 = build_simple_pdf(
        "Campus Bus Pass Circular 2026",
        [["## Section 1: Bus Pass Renewal", "Bus pass renewal cost is Rs. 12,500 per academic year at Transport Desk."]],
    )
    up = client.post(
        "/api/documents/upload",
        headers=staff_headers,
        files={"file": ("Bus Pass Circular 2026.pdf", pdf_v1, "application/pdf")},
        data={"category": "General", "title": "Campus Bus Pass Circular 2026"},
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["id"]

    # Wait/poll detail (TestClient runs BackgroundTasks synchronously before returning!)
    detail = client.get(f"/api/documents/{doc_id}", headers=staff_headers)
    assert detail.status_code == 200
    assert detail.json()["sync_status"] == "indexed"
    assert detail.json()["version"] == 1

    # 3. Student chat now answers accurately with citation!
    after_v1 = client.post("/api/chat", json={"message": "Bus pass renewal cost entha?"})
    assert after_v1.json()["fallback"] is False
    assert "12,500" in after_v1.json()["answer"]
    assert any("Bus Pass Circular 2026.pdf" in c["filename"] for c in after_v1.json()["citations"])

    # 4. Replace circular with updated fee Rs. 13,000
    pdf_v2 = build_simple_pdf(
        "Campus Bus Pass Circular 2026 Revised",
        [["## Section 1: Bus Pass Renewal", "Revised bus pass renewal cost is Rs. 13,000 per academic year at Transport Desk."]],
    )
    rep = client.post(
        f"/api/documents/{doc_id}/replace",
        headers=staff_headers,
        files={"file": ("Bus Pass Circular 2026 Revised.pdf", pdf_v2, "application/pdf")},
        data={"notes": "Revised annual bus pass fee"},
    )
    assert rep.status_code == 200, rep.text
    assert rep.json()["version"] == 2

    detail_v2 = client.get(f"/api/documents/{doc_id}", headers=staff_headers)
    assert len(detail_v2.json()["versions"]) == 2
    assert detail_v2.json()["sync_status"] == "indexed"

    after_v2 = client.post("/api/chat", json={"message": "Bus pass renewal cost entha?"})
    assert after_v2.json()["fallback"] is False
    assert "13,000" in after_v2.json()["answer"]

    # 5. Download endpoint serves real PDF bytes
    dl = client.get(f"/api/documents/{doc_id}/file")
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("application/pdf")
    assert dl.content.startswith(b"%PDF-")

    # 6. Search & category filters work
    listed = client.get("/api/documents?category=Fees&search=Fee", headers=staff_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] >= 2

    # 7. Archive removes document from chatbot answers
    deleted = client.delete(f"/api/documents/{doc_id}?hard=true", headers=staff_headers)
    assert deleted.status_code == 200
    after_del = client.post("/api/chat", json={"message": "Bus pass renewal cost entha?"})
    assert after_del.json()["fallback"] is True


def test_upload_rejects_invalid_file_signature(client: TestClient, staff_headers: dict[str, str]) -> None:
    resp = client.post(
        "/api/documents/upload",
        headers=staff_headers,
        files={"file": ("spoof.pdf", b"hello not a pdf", "application/pdf")},
        data={"category": "Fees"},
    )
    assert resp.status_code == 400


def test_public_library_sort_uploader_thumbnail_preview_and_inline(client: TestClient) -> None:
    newest = client.get("/api/documents/public?sort=newest")
    oldest = client.get("/api/documents/public?sort=oldest")
    assert newest.status_code == 200
    assert oldest.status_code == 200

    n_items = newest.json()["items"]
    o_items = oldest.json()["items"]
    assert len(n_items) == len(SAMPLE_CIRCULARS)
    # Verify newest/oldest ordering by updated_at
    assert n_items[0]["updated_at"] >= n_items[-1]["updated_at"]
    assert o_items[0]["updated_at"] <= o_items[-1]["updated_at"]
    assert n_items[0]["id"] == o_items[-1]["id"]

    sample = n_items[0]
    assert sample["uploaded_by"]
    assert sample["uploaded_by_name"]
    assert sample["thumbnail_url"].startswith(f"/api/documents/{sample['id']}/thumbnail")

    # PDF front-page thumbnail renders a real cached PNG
    thumb = client.get(sample["thumbnail_url"])
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/png"
    assert thumb.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert "public" in thumb.headers.get("cache-control", "").lower()

    # Inline PDF preview returns Content-Disposition: inline
    inline = client.get(sample["inline_url"])
    assert inline.status_code == 200
    assert "inline" in inline.headers.get("content-disposition", "").lower()
    assert inline.content.startswith(b"%PDF-")

    # Preview metadata endpoint returns extracted pages
    prev = client.get(sample["preview_url"])
    assert prev.status_code == 200
    pv = prev.json()
    assert pv["is_pdf"] is True
    assert pv["pages"]
    assert pv["uploaded_by_name"] == sample["uploaded_by_name"]


def test_burst_cache_and_buffered_metrics(client: TestClient, staff_headers: dict[str, str]) -> None:
    # Repeat same anonymous query 25 times; verify consistent answers & buffered metric flush
    for _ in range(25):
        r = client.post("/api/chat", json={"message": "Exam timetable eppudu start avutundi?"})
        assert r.status_code == 200
        assert "19 February 2026" in r.json()["answer"]

    m = client.get("/api/kb/metrics", headers=staff_headers)
    assert m.status_code == 200
    assert m.json()["total_queries"] == 25
    assert m.json()["grounded_answers"] == 25

