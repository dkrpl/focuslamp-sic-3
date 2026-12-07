import sys
from pathlib import Path

import httpx
import pytest

WEB = Path(__file__).resolve().parents[1]
BACKEND = WEB.parent / "backend-fastapi"
for p in (WEB, BACKEND):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


@pytest.fixture(autouse=True)
def _isolasi_dari_layanan_asli(monkeypatch):
    """Tes TIDAK BOLEH menyentuh Firebase/EMQX/Gemini asli.

    backend-fastapi/app/main.py membaca backend-fastapi/.env saat di-import (DB_BACKEND=firebase di laptop tim).
    Karena .env tidak menimpa variabel yang sudah ada, nilai aman di bawah ini dipasang lebih dulu.
    """
    monkeypatch.setenv("DB_BACKEND", "sqlite")
    monkeypatch.setenv("MQTT_ENABLED", "false")
    monkeypatch.setenv("LLM_PROVIDER", "disabled")
    monkeypatch.setenv("PUSH_ENABLED", "false")
    for key in ("FIREBASE_SERVICE_ACCOUNT_JSON", "FIREBASE_SERVICE_ACCOUNT_FILE", "FIREBASE_DATABASE_URL",
                "FIREBASE_WEB_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.setenv(key, "")


@pytest.fixture()
def backend(tmp_path, monkeypatch):
    """Backend FastAPI asli (tanpa MQTT/LLM) yang dipanggil dashboard lewat transport uji."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DATASET_PATH", str(tmp_path / "dataset_uji.csv"))  # jangan sentuh dataset asli
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", "AdminUji#2026")
    monkeypatch.setenv("DEFAULT_DEVICE_CLAIM_SECRET", "FL01-PAIR")
    monkeypatch.setenv("MQTT_ENABLED", "false")
    monkeypatch.setenv("LLM_PROVIDER", "disabled")
    monkeypatch.setenv("JWT_SECRET", "rahasia-uji-dashboard-minimal-tiga-puluh-dua-karakter")
    from fastapi.testclient import TestClient

    import api_client
    from app.config import load_settings
    from app.main import create_app

    app = create_app(load_settings(env_file=tmp_path / "x.env"), connect_mqtt=False)
    with TestClient(app, base_url="http://127.0.0.1:8000") as c:
        def relay(req: httpx.Request) -> httpx.Response:
            r = c.request(req.method, req.url.path, params=req.url.params, headers=dict(req.headers), content=req.content)
            return httpx.Response(r.status_code, content=r.content, headers={"content-type": r.headers.get("content-type", "")})

        monkeypatch.setattr(api_client, "DEFAULT_TRANSPORT", httpx.MockTransport(relay))
        yield c
