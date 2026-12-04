"""Konfigurasi backend FastAPI FocusLamp, dibaca dari `backend-fastapi/.env`.

Semua kredensial (EMQX, Gemini, JWT, admin) HANYA ada di `.env` yang sudah masuk .gitignore.
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _path(name: str, default: Path) -> Path:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    p = Path(raw)
    return p if p.is_absolute() else (BACKEND_DIR / p).resolve()


def _is_placeholder(value: str) -> bool:
    return not value or value.upper().startswith("ISI_")


@dataclass
class Settings:
    data_dir: Path
    model_path: Path
    metrics_path: Path
    jwt_secret: str
    jwt_expire_hours: int
    cors_origins: list[str] = field(default_factory=list)
    mqtt_enabled: bool = True
    mqtt_host: str = ""
    mqtt_port: int = 8883
    mqtt_use_tls: bool = True
    mqtt_username: str = ""
    mqtt_password: str = ""
    device_code: str = "fl-01"
    topic_prefix: str = "sic8/focuslamp"
    live_stale_sec: int = 15
    # Database: sqlite (laptop/offline) | firebase (database utama, dipakai bersama Android)
    db_backend: str = "sqlite"
    firebase_database_url: str = ""
    firebase_web_api_key: str = ""
    # File dataset yang diisi halaman "Rekam Dataset" (sama dengan keluaran ml/collect_dataset.py)
    dataset_path: Path = PROJECT_DIR / "ml" / "data" / "dataset_focuslamp_stage3.csv"


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or (BACKEND_DIR / ".env"), override=False)
    data_dir = _path("DATA_DIR", BACKEND_DIR / "data")
    data_dir.mkdir(parents=True, exist_ok=True)

    # JWT secret: wajib dari .env. Bila kosong/placeholder dibuat acak sekali lalu disimpan
    # di data/.jwt_secret (folder data/ di-.gitignore) supaya token tetap valid setelah restart.
    jwt_secret = os.environ.get("JWT_SECRET", "").strip()
    if _is_placeholder(jwt_secret):
        secret_file = data_dir / ".jwt_secret"
        if secret_file.exists():
            jwt_secret = secret_file.read_text(encoding="utf-8").strip()
        else:
            jwt_secret = secrets.token_urlsafe(48)
            secret_file.write_text(jwt_secret, encoding="utf-8")

    cors = [o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()]

    return Settings(
        data_dir=data_dir,
        model_path=_path("ML_MODEL_PATH", PROJECT_DIR / "ml" / "artifacts" / "focus_classifier.joblib"),
        metrics_path=_path("ML_METRICS_PATH", PROJECT_DIR / "ml" / "artifacts" / "metrics.json"),
        jwt_secret=jwt_secret,
        jwt_expire_hours=int(os.environ.get("JWT_EXPIRE_HOURS", "72")),
        cors_origins=cors or ["*"],
        mqtt_enabled=_bool("MQTT_ENABLED", True),
        mqtt_host=os.environ.get("MQTT_BROKER_HOST", "").strip(),
        mqtt_port=int(os.environ.get("MQTT_BROKER_PORT", "8883")),
        mqtt_use_tls=_bool("MQTT_USE_TLS", True),
        mqtt_username=os.environ.get("MQTT_USERNAME", "").strip(),
        mqtt_password=os.environ.get("MQTT_PASSWORD", ""),
        device_code=os.environ.get("DEVICE_CODE", "fl-01").strip() or "fl-01",
        topic_prefix=os.environ.get("MQTT_TOPIC_PREFIX", "sic8/focuslamp").strip() or "sic8/focuslamp",
        live_stale_sec=int(os.environ.get("LIVE_STALE_SEC", "15")),
        db_backend=(os.environ.get("DB_BACKEND", "sqlite").strip().lower() or "sqlite"),
        firebase_database_url=_clean_secret(os.environ.get("FIREBASE_DATABASE_URL", "")),
        firebase_web_api_key=_clean_secret(os.environ.get("FIREBASE_WEB_API_KEY", "")),
        dataset_path=_path("DATASET_PATH", PROJECT_DIR / "ml" / "data" / "dataset_focuslamp_stage3.csv"),
    )


def _clean_secret(value: str) -> str:
    value = value.strip()
    return "" if _is_placeholder(value) else value
