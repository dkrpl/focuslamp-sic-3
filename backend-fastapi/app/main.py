"""FocusLamp API — server pusat Stage 3 (FastAPI).

Satu-satunya komponen yang tersambung ke MQTT EMQX, memuat model scikit-learn, menyimpan
database, dan memanggil LLM. Dashboard Streamlit dan aplikasi Android hanya memanggil REST API ini.

Jalankan:  uvicorn app.main:app --host 0.0.0.0 --port 8000
Dokumentasi interaktif: http://127.0.0.1:8000/docs
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from . import __version__
from .config import Settings, load_settings
from .routers import admin, assistant, auth, dataset, devices, health, model, sessions
from .state import build_state

DESCRIPTION = """
REST API **FocusLamp** (SIC Batch 8 · Stage 3 · Team The Matrix).

Alur: ESP32 → MQTT → **FastAPI** (model ML 4 kelas + database + LLM) → Streamlit & Android.

1. Daftar lewat `/auth/register`, lalu login di `/auth/login`.
2. Klik **Authorize** dan tempel `access_token`.
3. Tautkan lampu di `/devices/claim`, lalu pantau `/devices/{kode}/live`.
"""


def create_app(settings: Settings | None = None, connect_mqtt: bool = True) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.focus = build_state(settings, connect_mqtt=connect_mqtt)
        yield
        if app.state.focus.bridge is not None:
            app.state.focus.bridge.stop()  # lepas giliran supaya jembatan lain langsung mengambil alih
        client = app.state.focus.mqtt.client
        if client is not None:
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:
                pass

    app = FastAPI(title="FocusLamp API", version=__version__, description=DESCRIPTION, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for r in (health, auth, devices, sessions, model, assistant, admin, dataset):
        app.include_router(r.router)

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/docs")

    return app


app = create_app()
