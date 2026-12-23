from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_campus.db"
    storage_dir = tmp_path / "documents"
    storage_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        app_env="testing",
        database_url=f"sqlite:///{db_file.as_posix()}",
        storage_dir=storage_dir,
        staff_username="teststaff",
        staff_password="StrongTestPassword!123",
        staff_display_name="Test Office Desk",
        jwt_secret_key="t" * 48,
        seed_sample_documents=True,
        embedding_provider="local",
        generator_provider="local",
        chat_rate_limit_per_min=200,
        login_rate_limit_per_min=50,
    )


@pytest.fixture()
def client(test_settings: Settings):
    app = create_app(override_settings=test_settings)
    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def staff_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/auth/login",
        json={"username": "teststaff", "password": "StrongTestPassword!123"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
