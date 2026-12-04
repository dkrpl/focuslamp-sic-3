"""Buat isi kotak "Secrets" Streamlit Community Cloud dari backend-fastapi/.env + firebase-key.json.

Jalankan dari folder SIC-8.3:   python web-streamlit\\buat_secrets.py
Hasil: backend-fastapi\\data\\secrets_streamlit_cloud.toml  (folder data/ sudah di-.gitignore)
Salin SELURUH isinya ke Streamlit Cloud -> App settings -> Secrets, lalu HAPUS file hasil ini.
"""
from __future__ import annotations

import json
import secrets
import sys
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
BACKEND_ENV = ROOT / "backend-fastapi" / ".env"
WEB_ENV = ROOT / "web-streamlit" / ".env"
OUT = ROOT / "backend-fastapi" / "data" / "secrets_streamlit_cloud.toml"

# Kunci yang dibawa ke Cloud (Ollama, MySQL, dan path file laptop sengaja tidak dibawa)
KEYS = [
    "FIREBASE_DATABASE_URL", "FIREBASE_WEB_API_KEY", "JWT_SECRET", "JWT_EXPIRE_HOURS",
    "ADMIN_INITIAL_EMAIL", "ADMIN_INITIAL_USERNAME", "ADMIN_INITIAL_PASSWORD", "ADMIN_INITIAL_FULL_NAME",
    "DEVICE_CODE", "DEFAULT_DEVICE_CLAIM_SECRET",
    "MQTT_ENABLED", "MQTT_BROKER_HOST", "MQTT_BROKER_PORT", "MQTT_USE_TLS", "MQTT_USERNAME", "MQTT_PASSWORD",
    "MQTT_TOPIC_PREFIX", "LIVE_STALE_SEC",
    "GEMINI_API_KEY", "GEMINI_MODEL", "LLM_TIMEOUT_SEC",
    "REFRESH_SEC", "REPO_URL", "VIDEO_URL", "REPORT_URL",
]
# Nilai yang dipaksa khusus Cloud
FORCED = {"DB_BACKEND": "firebase", "API_MODE": "local", "LLM_PROVIDER": "gemini", "BRIDGE_NAME": "Streamlit Cloud"}
WAJIB = ["FIREBASE_DATABASE_URL", "FIREBASE_WEB_API_KEY", "ADMIN_INITIAL_PASSWORD", "MQTT_BROKER_HOST",
         "MQTT_USERNAME", "MQTT_PASSWORD", "GEMINI_API_KEY"]


def _placeholder(v: str | None) -> bool:
    return not v or str(v).strip().upper().startswith("ISI_")


def main() -> int:
    if not BACKEND_ENV.exists():
        print(f"[GAGAL] {BACKEND_ENV} belum ada.")
        return 1
    env = {**dotenv_values(WEB_ENV), **dotenv_values(BACKEND_ENV)} if WEB_ENV.exists() else dict(dotenv_values(BACKEND_ENV))
    key_file = ROOT / "backend-fastapi" / (env.get("FIREBASE_SERVICE_ACCOUNT_FILE") or "firebase-key.json")
    if not key_file.exists():
        print(f"[GAGAL] File kunci Firebase tidak ditemukan: {key_file}")
        return 1
    account = json.loads(key_file.read_text(encoding="utf-8"))

    lines = ["# Secrets FocusLamp untuk Streamlit Community Cloud — RAHASIA, jangan dibagikan.", ""]
    for k, v in FORCED.items():
        lines.append(f"{k} = {json.dumps(v)}")
    kosong = []
    for k in KEYS:
        v = env.get(k)
        if k == "JWT_SECRET" and _placeholder(v):
            v = secrets.token_urlsafe(48)  # supaya login tidak terputus tiap kali Cloud menyala ulang
        if _placeholder(v):
            if k in WAJIB:
                kosong.append(k)
            continue
        lines.append(f"{k} = {json.dumps(str(v))}")
    lines += ["", "[firebase_service_account]"]
    lines += [f"{k} = {json.dumps(v)}" for k, v in account.items()]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] Dibuat: {OUT}")
    n = sum(1 for ln in lines[: lines.index("[firebase_service_account]")] if " = " in ln)
    print(f"     {n} pengaturan + kunci Firebase project `{account.get('project_id')}`")
    if kosong:
        print("[PERINGATAN] Belum diisi di .env (fitur terkait tidak akan jalan di Cloud): " + ", ".join(kosong))
    print("\nLangkah berikutnya: buka file itu, salin SELURUH isinya ke Streamlit Cloud -> Settings -> Secrets -> Save,")
    print("lalu HAPUS file tersebut dari laptop.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
