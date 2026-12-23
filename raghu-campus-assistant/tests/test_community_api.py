from __future__ import annotations

from fastapi.testclient import TestClient


def test_complaint_submit_privacy_block_and_admin_workflow(
    client: TestClient,
    staff_headers: dict[str, str],
) -> None:
    # Rejects unauthenticated admin access
    assert client.get("/api/complaints").status_code == 401

    # Zero-PII guard blocks Aadhaar/phone inside complaint text
    blocked = client.post(
        "/api/complaints",
        json={
            "category": "Fees",
            "subject": "Scholarship issue",
            "description": "My Aadhaar number is 2345 6789 0123 please check.",
        },
    )
    assert blocked.status_code == 400

    # Valid genuine anonymous complaint succeeds immediately without OTP
    created = client.post(
        "/api/complaints",
        json={
            "category": "Hostel",
            "subject": "Drinking water cooler repair",
            "description": "The water cooler on Block B 2nd floor corridor is not cooling properly.",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["submitted"] is True
    assert body["verification_required"] is False
    c_id = body["complaint"]["id"]
    assert body["complaint"]["reference_code"].startswith("CMP-")
    assert body["complaint"]["verification_status"] == "anonymous_genuine"
    assert body["complaint"]["status"] == "open"

    # Non-genuine / prank complaint asks for secondary confirmation + Gmail OTP
    flagged = client.post(
        "/api/complaints",
        json={
            "category": "General",
            "subject": "test prank",
            "description": "asdfghjkl fake message lol",
        },
    )
    assert flagged.status_code == 202, flagged.text
    f_body = flagged.json()
    assert f_body["submitted"] is False
    assert f_body["verification_required"] is True

    # Request Gmail OTP (non-gmail rejected)
    assert client.post("/api/complaints/request-otp", json={"email": "user@yahoo.com"}).status_code == 400
    otp_req = client.post("/api/complaints/request-otp", json={"email": "student.check@gmail.com"})
    assert otp_req.status_code == 200, otp_req.text
    dev_otp = otp_req.json()["dev_otp_preview"]
    assert dev_otp and len(dev_otp) == 6

    # Verify OTP and submit flagged complaint with issued token
    otp_ver = client.post(
        "/api/complaints/verify-otp",
        json={"email": "student.check@gmail.com", "otp": dev_otp},
    )
    assert otp_ver.status_code == 200, otp_ver.text
    otp_token = otp_ver.json()["otp_token"]

    verified_sub = client.post(
        "/api/complaints",
        json={
            "category": "General",
            "subject": "test prank",
            "description": "asdfghjkl fake message lol",
            "otp_token": otp_token,
        },
    )
    assert verified_sub.status_code == 201, verified_sub.text
    vs = verified_sub.json()["complaint"]
    assert vs["verification_status"] == "otp_verified"
    assert "@gmail.com" in (vs["verified_email_masked"] or "")

    # Admin lists & updates status + note
    listed = client.get("/api/complaints", headers=staff_headers)
    assert listed.status_code == 200
    assert any(item["id"] == c_id for item in listed.json()["items"])

    updated = client.patch(
        f"/api/complaints/{c_id}",
        headers=staff_headers,
        json={"status": "resolved", "admin_note": "Technician replaced the cooling compressor."},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "resolved"
    assert "compressor" in updated.json()["admin_note"]


def test_notices_public_and_admin_lifecycle(
    client: TestClient,
    staff_headers: dict[str, str],
) -> None:
    assert client.post("/api/notices", json={"title": "Test", "message": "Hello world"}).status_code == 401

    created = client.post(
        "/api/notices",
        headers=staff_headers,
        json={
            "title": "Heavy Rain Alert",
            "message": "Afternoon classes are moved online today due to heavy rain advisory.",
            "severity": "urgent",
            "category": "General",
        },
    )
    assert created.status_code == 201, created.text
    n_id = created.json()["id"]

    pub = client.get("/api/notices")
    assert pub.status_code == 200
    data = pub.json()
    assert data["urgent_count"] >= 1
    assert any(item["id"] == n_id for item in data["items"])

    deleted = client.delete(f"/api/notices/{n_id}", headers=staff_headers)
    assert deleted.status_code == 200

    pub_after = client.get("/api/notices").json()
    assert not any(item["id"] == n_id for item in pub_after["items"])
