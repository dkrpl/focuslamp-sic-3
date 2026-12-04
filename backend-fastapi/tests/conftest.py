import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

ADMIN_PASS = "AdminUji#2026"


@pytest.fixture(params=["sqlite", "firebase-memory"])
def client(request, tmp_path, monkeypatch):
    """Setiap tes API dijalankan dua kali: database SQLite dan database Firebase (tiruan di memori)."""
    monkeypatch.setenv("DB_BACKEND", request.param)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DATASET_PATH", str(tmp_path / "dataset_uji.csv"))  # jangan sentuh dataset asli
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", ADMIN_PASS)
    monkeypatch.setenv("DEFAULT_DEVICE_CLAIM_SECRET", "FL01-PAIR")
    monkeypatch.setenv("DEVICE_CODE", "fl-01")
    monkeypatch.setenv("MQTT_ENABLED", "false")
    monkeypatch.setenv("MYSQL_ENABLED", "false")
    monkeypatch.setenv("LLM_PROVIDER", "disabled")
    monkeypatch.setenv("JWT_SECRET", "rahasia-khusus-pengujian-saja-minimal-32-karakter")
    from fastapi.testclient import TestClient

    from app.config import load_settings
    from app.main import create_app

    app = create_app(load_settings(env_file=tmp_path / "tidak_ada.env"), connect_mqtt=False)
    with TestClient(app) as c:
        yield c


def register_and_login(client, username="budi", password="rahasia123"):
    r = client.post(
        "/auth/register",
        json={"email": f"{username}@contoh.com", "username": username, "password": password, "full_name": username.title()},
    )
    assert r.status_code == 201, r.text
    r = client.post("/auth/login", json={"identifier": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def admin_headers(client):
    r = client.post("/auth/login", json={"identifier": "admin", "password": ADMIN_PASS})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
