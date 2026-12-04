"""Wadah layanan bersama (DB, ML, LLM, MQTT) yang dibuat sekali saat server menyala."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from .config import PROJECT_DIR, Settings
from .services.dataset_recorder import DatasetRecorder
from .services.db_service import FocusDBService
from .services.firebase_bridge import FirebaseBridge
from .services.firebase_db_service import FirebaseDBService
from .services.llm_service import FocusLLMAssistant
from .services.ml_service import FocusMLService
from .services.mqtt_bridge import FocusMqttWorker


@dataclass
class AppState:
    settings: Settings
    db: FocusDBService | FirebaseDBService
    ml: FocusMLService
    llm: FocusLLMAssistant
    mqtt: FocusMqttWorker
    bridge: FirebaseBridge | None = None
    recorder: DatasetRecorder | None = None

    def bridge_label(self) -> str:
        if self.bridge is not None:
            return self.bridge.status_label()
        if isinstance(self.db, FirebaseDBService):
            return "Jembatan Firebase nonaktif (MQTT belum diatur)"
        return "Tidak dipakai (database SQLite)"


def build_db(settings: Settings) -> FocusDBService | FirebaseDBService:
    """Pilih database sesuai DB_BACKEND. Bila Firebase gagal, server tetap jalan memakai SQLite
    dan alasannya terlihat di /health (supaya demo tidak mati total)."""
    backend = settings.db_backend
    if backend == "firebase-memory":  # khusus pengujian otomatis
        from .services.firebase_auth import MemoryAuthProvider
        from .services.firebase_store import MemoryRtdbStore

        return FirebaseDBService(MemoryRtdbStore(), MemoryAuthProvider(), data_dir=settings.data_dir)
    if backend == "firebase":
        try:
            from .services.firebase_auth import FirebaseAuthProvider
            from .services.firebase_store import FirebaseRtdbStore, load_service_account

            if not settings.firebase_database_url:
                raise ValueError("FIREBASE_DATABASE_URL belum diisi")
            account = load_service_account()
            if account is None and not os.environ.get("FIREBASE_DATABASE_EMULATOR_HOST"):
                raise ValueError("kunci akun layanan Firebase belum diisi (FIREBASE_SERVICE_ACCOUNT_FILE / _JSON)")
            store = FirebaseRtdbStore(settings.firebase_database_url, account)
            auth = FirebaseAuthProvider(store.app, settings.firebase_web_api_key)
            return FirebaseDBService(store, auth, data_dir=settings.data_dir)
        except Exception as exc:
            print(f"[DB] Firebase gagal dipakai ({exc}). Sementara memakai SQLite lokal.")
            db = FocusDBService(sqlite_path=settings.data_dir / "focuslamp_local.db")
            db.firebase_error = str(exc)
            return db
    return FocusDBService(sqlite_path=settings.data_dir / "focuslamp_local.db")


def build_state(settings: Settings, connect_mqtt: bool = True) -> AppState:
    db = build_db(settings)
    ml = FocusMLService(settings.model_path, settings.metrics_path)
    llm = FocusLLMAssistant()
    mqtt = FocusMqttWorker(
        ml_service=ml,
        db_service=db,
        broker=settings.mqtt_host,
        port=settings.mqtt_port,
        username=settings.mqtt_username,
        password=settings.mqtt_password,
        device_code=settings.device_code,
        topic_prefix=settings.topic_prefix,
        use_tls=settings.mqtt_use_tls,
        # Hanya FastAPI yang tersambung ke MQTT (Streamlit & Android lewat REST API)
        enabled=settings.mqtt_enabled and connect_mqtt,
        log_dir=settings.data_dir,
    )
    state = AppState(settings=settings, db=db, ml=ml, llm=llm, mqtt=mqtt)
    # Halaman Rekam Dataset: data telemetry lampu ditangkap saat admin menekan Mulai rekam
    state.recorder = DatasetRecorder(settings.dataset_path, PROJECT_DIR)
    mqtt.on_telemetry = state.recorder.feed
    # Jembatan lampu -> Firebase (untuk Android) hanya bila database Firebase dan MQTT benar-benar aktif
    if isinstance(db, FirebaseDBService) and mqtt.enabled and mqtt.configured():
        from .utils import live_snapshot, to_jsonable

        def chat_fn(uid: str, question: str, device_code: str | None) -> dict:
            # Sama persis dengan endpoint /assistant/chat di web (konteks data nyata + AI berlapis)
            from .routers.assistant import build_user_context

            user = db.get_user(uid)
            # Pertanyaan dari aplikasi Android -> bahasa sehari-hari tanpa istilah teknis
            result = state.llm.ask(question, build_user_context(state, user, device_code), audience="user")
            if result.get("provider_used") != "validation":
                db.save_chat_log(uid, result["provider_used"], question, result["reply"])
            return result

        state.bridge = FirebaseBridge(db, mqtt, live_fn=lambda code: to_jsonable(live_snapshot(state, code)),
                                      chat_fn=chat_fn, pusher=_make_pusher(db))
    return state


def _make_pusher(db: Any):
    """Push Focus Shield ke HP lewat Firebase Cloud Messaging (bisa dimatikan dengan PUSH_ENABLED=false)."""
    from .services.push_service import ShieldPusher, fcm_send_fn

    if os.environ.get("PUSH_ENABLED", "true").strip().lower() in ("0", "false", "no", "off"):
        return None
    app = getattr(db.store, "app", None)
    return ShieldPusher(db, fcm_send_fn(app) if app is not None else None)
