"""Pengujian layanan inti (DB, ML, MQTT, LLM, analitik) yang dipakai backend FastAPI."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
for p in (BACKEND_DIR, PROJECT_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.services.analytics_service import compute_gamification, compute_weekly_recommendation, generate_preview_two_week_sessions
from app.services.db_service import FocusDBService
from app.services.llm_service import FocusLLMAssistant, build_grounded_context
from ml.train_stage3 import generate_bootstrap_test_dataset, train_and_evaluate
from app.services.ml_service import FocusMLService
from app.services.mqtt_bridge import FocusMqttWorker


def test_ml_service_and_mqtt_worker_live_prediction(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DEFAULT_DEVICE_CLAIM_SECRET", "FL01-PAIR")
    csv_path = generate_bootstrap_test_dataset(tmp_path / "sample.csv", seed=7)
    artifacts = tmp_path / "artifacts"
    train_and_evaluate(csv_path, artifacts_dir=artifacts, is_real_sensor_data=False)

    svc = FocusMLService(artifacts / "focus_classifier.joblib", artifacts / "metrics.json")
    db = FocusDBService(sqlite_path=tmp_path / "local.db", mysql_url="")
    assert svc.is_ready

    res = svc.predict(distance_cm=54.0, distance_std=1.0, distance_delta=-1.0, light_pct=10, dock=True)
    assert res["label"] == "LOW_LIGHT_RISK"
    assert res["confidence"] > 0.5
    assert "CAHAYA KURANG" in res["actuator"]["oled_text"]

    # Daftarkan user & klaim fl-01 agar telemetri & sesi otomatis terikat ke user tersebut
    ok, _, user = db.register_user("deny@example.com", "deny", "secret123", "Deny")
    assert ok and user
    ok_claim, _ = db.claim_device(user["id"], "fl-01", "FL01-PAIR")
    assert ok_claim

    worker = FocusMqttWorker(ml_service=svc, db_service=db, enabled=False, log_dir=tmp_path / "logs")
    sent_cmds: list[dict] = []
    worker.send_cmd = lambda payload, device_code=None: (sent_cmds.append(payload) or (True, "ok"))  # type: ignore

    telemetry = json.dumps(
        {
            "device": "fl-01",
            "distance_cm": 175.0,
            "distance_std": 2.0,
            "distance_delta": 120.0,
            "light_raw": 1600,
            "light_pct": 60,
            "dock": True,
        }
    )
    pred = worker.handle_message("sic8/focuslamp/fl-01/telemetry", telemetry)
    assert pred is not None and pred["label"] == "AWAY"
    assert len(sent_cmds) == 1 and sent_cmds[0]["action"] == "apply_prediction"

    # Pastikan prediksi tercatat di DB milik user `deny`
    pdf = db.get_user_predictions_df(user["id"])
    assert len(pdf) == 1 and pdf.iloc[0]["label"] == "AWAY"


def test_mqtt_worker_respects_edge_impulse_without_overwriting(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DEFAULT_DEVICE_CLAIM_SECRET", "FL01-PAIR")
    csv_path = generate_bootstrap_test_dataset(tmp_path / "sample.csv", seed=11)
    artifacts = tmp_path / "artifacts"
    train_and_evaluate(csv_path, artifacts_dir=artifacts, is_real_sensor_data=False)

    svc = FocusMLService(artifacts / "focus_classifier.joblib", artifacts / "metrics.json")
    db = FocusDBService(sqlite_path=tmp_path / "edge.db", mysql_url="")
    ok, _, user = db.register_user("edge@example.com", "edgeuser", "secret123", "Edge User")
    assert ok and user
    assert db.claim_device(user["id"], "fl-01", "FL01-PAIR")[0]

    worker = FocusMqttWorker(ml_service=svc, db_service=db, enabled=False, log_dir=tmp_path / "logs")
    sent_cmds: list[dict] = []
    worker.send_cmd = lambda payload, device_code=None: (sent_cmds.append(payload) or (True, "ok"))  # type: ignore

    edge_telemetry = json.dumps(
        {
            "device": "fl-01",
            "state": "FOCUS",
            "distance_cm": 54.0,
            "distance_std": 1.1,
            "distance_delta": -1.0,
            "light_raw": 3500,
            "light_pct": 14,
            "dock": True,
            "ml_source": "edge",
            "ml_label": "LOW_LIGHT_RISK",
            "ml_conf": 0.91,
        }
    )
    pred = worker.handle_message("sic8/focuslamp/fl-01/telemetry", edge_telemetry)
    assert pred is not None
    assert pred["label"] == "LOW_LIGHT_RISK"
    assert pred["confidence"] == 0.91
    assert pred["source"] == "edge_impulse"
    assert sent_cmds == []  # Jangan kirim apply_prediction agar tidak menimpa Edge Impulse di ESP32

    pdf = db.get_user_predictions_df(user["id"])
    assert len(pdf) == 1
    assert pdf.iloc[0]["label"] == "LOW_LIGHT_RISK"
    assert pdf.iloc[0]["source"] == "edge_impulse"


def test_mqtt_worker_skips_actuator_cmd_when_device_idle_or_ready(tmp_path: Path):
    csv_path = generate_bootstrap_test_dataset(tmp_path / "sample.csv", seed=13)
    artifacts = tmp_path / "artifacts"
    train_and_evaluate(csv_path, artifacts_dir=artifacts, is_real_sensor_data=False)

    svc = FocusMLService(artifacts / "focus_classifier.joblib", artifacts / "metrics.json")
    db = FocusDBService(sqlite_path=tmp_path / "idle.db", mysql_url="")
    worker = FocusMqttWorker(ml_service=svc, db_service=db, enabled=False, log_dir=tmp_path / "logs")
    sent_cmds: list[dict] = []
    worker.send_cmd = lambda payload, device_code=None: (sent_cmds.append(payload) or (True, "ok"))  # type: ignore

    for inactive_state in ("IDLE", "READY", "SELESAI", "END_PAKSA", "DITINGGAL"):
        payload = json.dumps(
            {
                "device": "fl-01",
                "state": inactive_state,
                "distance_cm": 175.0,
                "distance_std": 2.0,
                "distance_delta": 120.0,
                "light_raw": 1600,
                "light_pct": 60,
                "dock": False,
                "ml_source": "none",
            }
        )
        pred = worker.handle_message("sic8/focuslamp/fl-01/telemetry", payload)
        assert pred is not None and pred["label"] == "AWAY"
    assert sent_cmds == []

    # Saat sesi aktif (FOCUS), server wajib kirim apply_prediction ke aktuator ESP32
    active_payload = json.dumps(
        {
            "device": "fl-01",
            "state": "FOCUS",
            "distance_cm": 54.0,
            "distance_std": 1.1,
            "distance_delta": -1.0,
            "light_raw": 3500,
            "light_pct": 14,
            "dock": True,
            "ml_source": "none",
        }
    )
    pred_active = worker.handle_message("sic8/focuslamp/fl-01/telemetry", active_payload)
    assert pred_active is not None and pred_active["label"] == "LOW_LIGHT_RISK"
    assert len(sent_cmds) == 1
    assert sent_cmds[0]["action"] == "apply_prediction"
    assert sent_cmds[0]["label"] == "LOW_LIGHT_RISK"


def test_multi_user_rbac_device_isolation_and_dedup(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", "Uji-Admin-Lokal-9")
    db = FocusDBService(sqlite_path=tmp_path / "rbac.db", mysql_url="")

    # Admin dari .env tersimpan & bisa login (tidak ada password bawaan di kode)
    ok_a, _, admin = db.authenticate("admin", "Uji-Admin-Lokal-9")
    assert ok_a and admin and admin["role"] == "admin"

    # Register 2 user biasa (tidak bisa dapat role admin lewat register)
    ok1, _, u1 = db.register_user("u1@example.com", "user1", "pass1234", "User Satu")
    ok2, _, u2 = db.register_user("u2@example.com", "user2", "pass1234", "User Dua")
    assert ok1 and ok2 and u1["role"] == "user" and u2["role"] == "user"

    # Admin mendaftarkan perangkat baru fl-02 & tercatat di Audit Log
    ok_reg, _, secret = db.admin_register_device(admin["id"], "fl-02", "Lampu Lab")
    assert ok_reg and secret
    assert len(db.admin_audit_logs_df()) >= 1

    # User 1 klaim fl-02 -> User 2 ditolak klaim perangkat milik User 1
    assert db.claim_device(u1["id"], "fl-02", secret)[0] is True
    assert db.claim_device(u2["id"], "fl-02", secret)[0] is False

    # Deduplikasi session_id (queued: true tidak boleh ganda)
    now_ts = int(time.time())
    ses_payload = {
        "device": "fl-02",
        "session_id": "fl-02-999",
        "start_ts": now_ts - 1200,
        "end_ts": now_ts,
        "target_s": 1200,
        "focus_s": 1200,
        "completion_ratio": 1.0,
        "result": "SELESAI",
        "end_reason": "waktu_habis",
        "queued": True,
    }
    db.save_focus_session(ses_payload)
    db.save_focus_session(ses_payload)
    assert len(db.get_user_sessions_df(u1["id"])) == 1
    assert len(db.get_user_sessions_df(u2["id"])) == 0

    # Admin suspend user2 -> user2 ditolak login
    assert db.admin_update_user(admin["id"], u2["id"], is_active=False)[0] is True
    assert db.authenticate("user2", "pass1234")[0] is False


def test_sqlite_offline_queue_when_mysql_unreachable(tmp_path: Path):
    # Simulasikan MYSQL_URL dikonfigurasi ke port mati -> harus fallback mulus ke SQLite & masuk antrean sync
    db = FocusDBService(
        sqlite_path=tmp_path / "spool.db",
        mysql_url="mysql+pymysql://invalid:invalid@127.0.0.1:1/nonexistent",
    )
    assert db.mysql_connected is False
    assert "SQLite Fallback" in db.active_backend_label()

    ok, _, user = db.register_user("off@example.com", "offline_u", "pass1234", "Offline User")
    assert ok and user
    db.save_focus_session(
        {
            "user_id": user["id"],
            "device_code": "fl-01",
            "external_session_id": "fl-01-off-1",
            "start_ts": 1700000000,
            "end_ts": 1700001500,
            "target_s": 1500,
            "focus_s": 1500,
            "completion_ratio": 1.0,
            "result": "SELESAI",
            "end_reason": "waktu_habis",
        }
    )
    assert db.pending_sync_count() >= 1
    assert len(db.get_user_sessions_df(user["id"])) == 1


def test_weekly_ai_and_gamification():
    df = generate_preview_two_week_sessions(seed=7)
    rec = compute_weekly_recommendation(df, include_demo=False)
    assert rec["ok"] is True
    assert rec["durasi"] == 15  # Minggu 2 sering gagal -> turun dari 20 ke 15 menit
    assert len(rec["poin"]) >= 2

    gam = compute_gamification(df, df.iloc[0:0])
    assert gam["longest_streak"] >= 7
    assert any(b["code"] == "STREAK_7" for b in gam["badges"])


def test_llm_assistant_graceful_fallback_and_grounding():
    llm = FocusLLMAssistant(provider="gemini", gemini_api_key="ISI_GEMINI_API_KEY_ANDA")
    ctx_empty = build_grounded_context(None, None, None)
    r_empty = llm.ask("Kenapa saya terdistraksi?", ctx_empty)
    assert r_empty["ok"] is False
    assert "belum ada data sensor" in r_empty["reply"].lower()

    fake_pred = {
        "timestamp_wib": "2026-11-21 20:00:00",
        "source": "simulation",
        "label": "DISTRACTED",
        "confidence": 0.94,
        "probabilities": {"DISTRACTED": 0.94},
        "features": {"distance_cm": 65.0, "distance_std": 9.8, "distance_delta": 10.0, "light_pct": 60, "dock": False},
        "actuator": {"lamp_action": "Kuning berkedip", "oled_text": "AI:TERGANGGU", "buzzer_action": "2x"},
    }
    ctx_full = build_grounded_context(fake_pred, {"total_rekaman": 5}, {"best_model": "RandomForest", "accuracy": 0.96})
    r_full = llm.ask("Jelaskan kondisiku", ctx_full)
    assert "DISTRACTED" in r_full["reply"]
    assert "94.0%" in r_full["reply"]
    assert "65.0 cm" in r_full["reply"]


def test_admin_password_generated_when_env_empty(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("ADMIN_INITIAL_PASSWORD", raising=False)
    db = FocusDBService(sqlite_path=tmp_path / "gen.db", mysql_url="")
    pw_file = tmp_path / "ADMIN_PASSWORD_AWAL.txt"
    assert pw_file.exists()
    generated = [ln.split(": ", 1)[1] for ln in pw_file.read_text(encoding="utf-8").splitlines()
                 if ln.startswith("password: ")][0]
    assert generated != "AdminFocus123!" and len(generated) >= 10
    assert db.authenticate("admin", generated)[0]
    assert not db.authenticate("admin", "AdminFocus123!")[0]


def test_admin_placeholder_from_env_example_is_not_used(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", "ISI_PASSWORD_ADMIN_ANDA")
    db = FocusDBService(sqlite_path=tmp_path / "ph.db", mysql_url="")
    assert not db.authenticate("admin", "ISI_PASSWORD_ADMIN_ANDA")[0]
    assert (tmp_path / "ADMIN_PASSWORD_AWAL.txt").exists()


def _sample_context():
    return build_grounded_context(
        {"label": "AWAY", "confidence": 0.91, "model_name": "RandomForest",
         "features": {"distance_cm": 180.0, "distance_std": 2.0, "distance_delta": 125.0, "light_pct": 60, "dock": True},
         "actuator": {"lamp_action": "NeoPixel merah redup", "oled_text": "AI:DITINGGAL"}},
        {"jumlah_prediksi": 3},
        None,
    )


def test_gemini_call_uses_model_system_rules_and_timeout(monkeypatch):
    import sys
    import types as pytypes

    captured = {}

    class FakeModels:
        def generate_content(self, model, contents, config):
            captured.update(model=model, contents=contents, config=config)
            return pytypes.SimpleNamespace(text="Kamu diprediksi AWAY karena jarak 180 cm.")

    class FakeClient:
        def __init__(self, api_key, http_options=None):
            captured.update(api_key=api_key, http_options=http_options)
            self.models = FakeModels()

    import google.genai as real_genai
    monkeypatch.setattr(real_genai, "Client", FakeClient)

    llm = FocusLLMAssistant(provider="gemini", gemini_api_key="kunci-uji", gemini_model="gemini-3.5-flash-lite",
                            timeout_sec=12)
    res = llm.ask("Kenapa saya AWAY?", _sample_context())
    assert res["ok"] and res["provider_used"] == "gemini:gemini-3.5-flash-lite"
    assert "180 cm" in res["reply"]
    assert captured["model"] == "gemini-3.5-flash-lite"
    assert "DILARANG KERAS mengarang" in captured["config"].system_instruction
    assert '"prediksi_kelas_ml": "AWAY"' in captured["contents"]   # konteks data nyata ikut terkirim
    assert '"distance_cm": 180.0' in captured["contents"]
    assert captured["http_options"].timeout == 12000


def test_gemini_error_falls_back_to_local_answer(monkeypatch):
    import google.genai as real_genai

    class BrokenClient:
        def __init__(self, *a, **k):
            raise RuntimeError("404 model not found")

    monkeypatch.setattr(real_genai, "Client", BrokenClient)
    llm = FocusLLMAssistant(provider="gemini", gemini_api_key="kunci-uji")
    res = llm.ask("Jelaskan kondisiku", _sample_context())
    assert not res["ok"] and res["provider_used"] == "fallback"
    assert "404 model not found" in res["reply"] and "AWAY" in res["reply"]


def test_ollama_call_sends_system_rules(monkeypatch):
    import httpx
    from app.services import llm_service

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": "Jawaban dari Ollama lokal."}})

    real_client = httpx.Client
    monkeypatch.setattr(llm_service.httpx, "Client",
                        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    llm = FocusLLMAssistant(provider="ollama", ollama_model="qwen2.5:3b")
    res = llm.ask("Halo", _sample_context())
    assert res["ok"] and res["reply"] == "Jawaban dari Ollama lokal."
    assert seen["url"].endswith("/api/chat")
    assert seen["body"]["messages"][0]["role"] == "system"
    assert "DILARANG KERAS" in seen["body"]["messages"][0]["content"]
    assert seen["body"]["options"]["temperature"] == 0.2


def test_urutan_provider_dan_label_status():
    llm = FocusLLMAssistant(provider="ollama", gemini_api_key="", ollama_model="qwen2.5:3b")
    assert llm.provider_order() == ["ollama"]
    llm.gemini_api_key = "kunci-uji"
    assert llm.provider_order() == ["ollama", "gemini"]
    assert "cadangan" in llm.status_label()
    assert FocusLLMAssistant(provider="gemini", gemini_api_key="kunci-uji").provider_order() == ["gemini", "ollama"]
    assert FocusLLMAssistant(provider="disabled").provider_order() == []
    assert FocusLLMAssistant(provider="gemini", gemini_api_key="ISI_GEMINI").provider_order() == ["ollama"]
