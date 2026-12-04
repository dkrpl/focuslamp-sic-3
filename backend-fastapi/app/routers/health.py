"""Cek kesehatan server (tanpa login) — dipakai Streamlit & Android sebelum login."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..deps import get_state
from ..state import AppState
from ..utils import WIB

from datetime import datetime

router = APIRouter(tags=["Sistem"])


@router.get("/health", summary="Status server, database, MQTT, model ML, dan LLM")
def health(state: AppState = Depends(get_state)):
    return {
        "status": "ok",
        "app": "FocusLamp API",
        "version": state_version(),
        "server_time_wib": datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S"),
        "database": state.db.active_backend_label(),
        "bridge": state.bridge_label(),
        "mqtt": {
            "configured": state.mqtt.configured(),
            "connected": bool(state.mqtt.conn.get("connected")),
            "last_error": state.mqtt.conn.get("last_error"),
        },
        "ml": {
            "ready": state.ml.is_ready,
            "is_real_sensor_data": state.ml.is_real_sensor_data,
            "model_name": (state.ml.bundle or {}).get("model_name"),
        },
        "llm": state.llm.status_label(),
    }


def state_version() -> str:
    from .. import __version__

    return __version__
