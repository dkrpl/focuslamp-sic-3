"""Mode `local`: jalankan layanan FocusLamp di dalam proses Streamlit (tanpa server FastAPI terpisah).

Kode layanannya tetap yang ada di folder `backend-fastapi` (database, model ML, jembatan MQTT, AI Assistant),
sehingga mode local dan mode remote (FastAPI) selalu memberi hasil yang sama.
Dibuat SEKALI per proses Streamlit (st.cache_resource), jadi jembatan MQTT tetap menyala selama Streamlit hidup.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import streamlit as st

import api_client

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend-fastapi"


def secrets_to_env() -> None:
    """Streamlit Cloud: salin isi Secrets ke environment, supaya kode yang sama dengan laptop (.env) bisa membacanya.

    - Kunci di level teratas (mis. DB_BACKEND, GEMINI_API_KEY) disalin apa adanya.
    - Bagian [firebase_service_account] (isi file kunci Firebase) diubah menjadi FIREBASE_SERVICE_ACCOUNT_JSON.
    Di laptop tidak ada Secrets, jadi fungsi ini diam saja dan .env yang dipakai.
    """
    try:
        if not st.secrets.load_if_toml_exists():
            return
        items = {k: st.secrets[k] for k in st.secrets.keys()}
    except Exception:
        return
    for key, val in items.items():
        if isinstance(val, (str, int, float, bool)) and not os.environ.get(key):
            os.environ[key] = str(val)
    sa = items.get("firebase_service_account")
    if sa is not None and not os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON"):
        os.environ["FIREBASE_SERVICE_ACCOUNT_JSON"] = json.dumps({k: sa[k] for k in sa.keys()})


secrets_to_env()


def mode() -> str:
    return os.environ.get("API_MODE", "local").strip().lower()


@st.cache_resource(show_spinner="Menyiapkan layanan FocusLamp (database, model ML, MQTT)…")
def _start_local():
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from fastapi.testclient import TestClient

    from app.config import load_settings
    from app.main import create_app
    from app.state import build_state

    settings = load_settings(BACKEND_DIR / ".env")  # kredensial EMQX/Gemini tetap di backend-fastapi/.env
    application = create_app(settings)
    application.state.focus = build_state(settings, connect_mqtt=True)
    # Klien di dalam proses: memanggil aplikasi langsung tanpa jaringan
    return TestClient(application, base_url="http://focuslamp.local", raise_server_exceptions=False)


def setup() -> str:
    """Panggil di awal app.py. Mengembalikan mode yang aktif."""
    if mode() == "local" and api_client.DEFAULT_TRANSPORT is None:
        api_client.LOCAL_CLIENT = _start_local()
    return mode()
