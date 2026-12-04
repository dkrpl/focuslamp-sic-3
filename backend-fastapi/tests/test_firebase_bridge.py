"""Tes jembatan Lampu (MQTT) <-> Firebase: data live, perintah Android, dan dua jembatan menyala bersamaan."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
for p in (BACKEND_DIR, PROJECT_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.services.firebase_auth import MemoryAuthProvider  # noqa: E402
from app.services.firebase_bridge import FirebaseBridge  # noqa: E402
from app.services.firebase_db_service import FirebaseDBService  # noqa: E402
from app.services.firebase_store import MemoryRtdbStore, tree_get  # noqa: E402
from app.services.ml_service import FocusMLService  # noqa: E402
from app.services.mqtt_bridge import FocusMqttWorker  # noqa: E402
from ml.train_stage3 import generate_bootstrap_test_dataset, train_and_evaluate  # noqa: E402

TOPIC = "sic8/focuslamp/fl-01"
TELE = json.dumps({"device": "fl-01", "state": "FOCUS", "distance_cm": 175.0, "distance_std": 2.0,
                   "distance_delta": 120.0, "light_raw": 1600, "light_pct": 60, "dock": True})


@pytest.fixture(scope="module")
def ml(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("ml")
    csv = generate_bootstrap_test_dataset(tmp / "sample.csv", seed=7)
    train_and_evaluate(csv, artifacts_dir=tmp / "art", is_real_sensor_data=False)
    return FocusMLService(tmp / "art" / "focus_classifier.joblib", tmp / "art" / "metrics.json")


def _instance(store, auth, ml, tmp_path, name):
    db = FirebaseDBService(store, auth, data_dir=tmp_path / name)
    worker = FocusMqttWorker(ml_service=ml, db_service=db, enabled=False, log_dir=tmp_path / name)
    sent: list[dict] = []
    worker.send_cmd = lambda payload, device_code=None: (sent.append(payload) or (True, "ok"))  # type: ignore
    worker.conn["connected"] = True

    def live(code):
        snap = worker.snapshot(code)
        return {"device_code": code, "state": (snap["telemetry"] or {}).get("state"),
                "prediction": {"label": (snap["prediction"] or {}).get("label")}}

    bridge = FirebaseBridge(db, worker, live_fn=live, name=name, start_threads=False)
    return db, worker, bridge, sent


@pytest.fixture()
def dua_jembatan(tmp_path, ml, monkeypatch):
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", "Uji-Admin-Firebase-9")
    monkeypatch.setenv("DEFAULT_DEVICE_CLAIM_SECRET", "FL01-PAIR")
    store, auth = MemoryRtdbStore(), MemoryAuthProvider()
    laptop = _instance(store, auth, ml, tmp_path, "Laptop")
    cloud = _instance(store, auth, ml, tmp_path, "Streamlit Cloud")
    db = laptop[0]
    _, _, user = db.register_user("andi@contoh.com", "andi", "pass1234", "Andi")
    db.claim_device(user["id"], "fl-01", "FL01-PAIR")
    return store, laptop, cloud, user


def test_hanya_satu_jembatan_aktif(dua_jembatan):
    store, (db_l, w_l, br_l, sent_l), (db_c, w_c, br_c, sent_c), user = dua_jembatan
    assert br_l.is_leader and not br_c.is_leader
    assert tree_get(store.data, "bridge/status/name") == "Laptop"
    assert tree_get(store.data, "bridge/status/online") is True
    assert "aktif" in br_l.status_label() and "Laptop" in br_c.status_label()

    # Kedua server menerima telemetri yang sama dari EMQX
    w_l.handle_message(f"{TOPIC}/telemetry", TELE)
    w_c.handle_message(f"{TOPIC}/telemetry", TELE)
    assert len(tree_get(store.data, "predictions/fl-01")) == 1     # tidak dobel
    assert len(sent_l) == 1 and sent_c == []                       # aktuator hanya dikirim sekali
    assert w_c.latest_prediction["fl-01"]["label"] == "AWAY"       # dashboard cadangan tetap tampil live

    live = tree_get(store.data, "live/fl-01")
    assert live["state"] == "FOCUS" and live["prediction"]["label"] == "AWAY"
    assert live["bridge"] == "Laptop" and live["updated_at_ms"] > 0

    # Sesi selesai dikirim ke dua server → tercatat sekali, terbaca di kedua dashboard
    ses = json.dumps({"device": "fl-01", "session_id": "s-77", "start_ts": int(time.time()) - 600,
                      "end_ts": int(time.time()), "target_s": 600, "focus_s": 600, "result": "SELESAI"})
    w_l.handle_message(f"{TOPIC}/session", ses)
    w_c.handle_message(f"{TOPIC}/session", ses)
    assert len(db_l.get_user_sessions_df(user["id"])) == 1
    assert len(db_c.get_user_sessions_df(user["id"])) == 1


def test_jembatan_cadangan_mengambil_alih(dua_jembatan):
    store, (_, _, br_l, _), (_, w_c, br_c, sent_c), _ = dua_jembatan
    br_l.stop()                                    # laptop dimatikan dengan rapi
    assert tree_get(store.data, "bridge/status/online") is False
    assert br_c.renew() and br_c.is_leader
    assert tree_get(store.data, "bridge/status/name") == "Streamlit Cloud"
    w_c.handle_message(f"{TOPIC}/telemetry", TELE)
    assert len(sent_c) == 1


def test_ambil_alih_saat_jembatan_aktif_mati_mendadak(dua_jembatan):
    store, (_, _, br_l, _), (_, _, br_c, _), _ = dua_jembatan
    assert not br_c.renew()                        # kunci laptop masih berlaku
    store.data["bridge"]["lease"]["expires_at"] = time.time() - 1   # laptop mati tanpa pamit (>30 dtk)
    assert br_c.renew() and br_c.is_leader
    assert not br_l.renew()                        # laptop hidup lagi → jadi cadangan, tidak berebut


def test_perintah_dari_android(dua_jembatan):
    store, (_, _, br_l, sent_l), (_, _, br_c, sent_c), user = dua_jembatan
    now_ms = int(time.time() * 1000)
    # Android menulis langsung ke Firebase
    store.update("/", {
        "cmd/fl-01/c1": {"action": "start", "duration_min": 25, "by": user["id"], "ts": now_ms},
        "cmd/fl-01/c2": {"action": "stop", "by": user["id"], "ts": now_ms - 10 * 60 * 1000},  # basi
        "cmd/fl-01/c3": {"action": "stop", "by": "orang-lain", "ts": now_ms},
        "cmd/fl-01/c4": {"action": "set_duration", "duration_min": 999, "by": user["id"], "ts": now_ms},
    })
    assert br_c.process_pending_commands() == 0 and sent_c == []   # jembatan cadangan tidak memproses
    assert br_l.process_pending_commands() == 4
    assert sent_l == [{"action": "start", "duration_min": 25}, {"action": "set_duration", "duration_min": 180}]
    res = tree_get(store.data, "cmd_result/fl-01")
    assert res["c1"]["ok"] is True
    assert res["c2"]["ok"] is False and "kedaluwarsa" in res["c2"]["message"]
    assert res["c3"]["ok"] is False and "pemilik" in res["c3"]["message"]
    assert tree_get(store.data, "cmd/fl-01") is None                # antrean perintah bersih
    assert br_l.process_pending_commands() == 0                     # tidak dieksekusi dua kali


def test_tanya_ai_dari_android(dua_jembatan):
    store, (_, _, br_l, _), (_, _, br_c, _), user = dua_jembatan
    asked = []

    def fake_ai(uid, question, code):
        asked.append((uid, question, code))
        return {"ok": True, "reply": "Coba sesi 25 menit dengan HP di dock.", "provider_used": "gemini:uji"}

    br_l.chat_fn = br_c.chat_fn = fake_ai
    now_ms = int(time.time() * 1000)
    store.update("/", {
        f"chat_req/{user['id']}/q1": {"question": "Tips fokus?", "ts": now_ms, "device_code": "fl-01"},
        f"chat_req/{user['id']}/q2": {"question": "Lama sekali", "ts": now_ms - 5 * 60 * 1000},
        "chat_req/penyusup/q3": {"question": "hai", "ts": now_ms},
    })
    assert br_c.process_chat_requests() == 0                      # cadangan diam
    assert br_l.process_chat_requests() == 3
    assert asked == [(user["id"], "Tips fokus?", "fl-01")]       # hanya pertanyaan sah yang sampai ke AI
    res = tree_get(store.data, f"chat_res/{user['id']}")
    assert res["q1"]["ok"] and res["q1"]["provider"] == "gemini:uji" and "25 menit" in res["q1"]["reply"]
    assert res["q2"]["ok"] is False and "kedaluwarsa" in res["q2"]["reply"]
    assert tree_get(store.data, "chat_res/penyusup/q3/ok") is False
    assert tree_get(store.data, "chat_req") is None
    assert br_l.process_chat_requests() == 0
