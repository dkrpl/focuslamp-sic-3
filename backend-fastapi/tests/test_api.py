"""Pengujian REST API FocusLamp (tanpa broker MQTT, tanpa LLM asli)."""
import json
import time

from conftest import admin_headers, register_and_login


def focus_state(client):
    return client.app.state.focus


def kirim_mqtt(client, kind, payload, device="fl-01"):
    """Meniru pesan yang dikirim ESP32 ke broker (dipanggil langsung ke jembatan MQTT)."""
    return focus_state(client).mqtt.handle_message(f"sic8/focuslamp/{device}/{kind}", json.dumps(payload))


def test_health_tanpa_login(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["ml"]["ready"] is True
    assert body["mqtt"]["connected"] is False


def test_register_login_me_dan_profil(client):
    h = register_and_login(client)
    me = client.get("/me", headers=h).json()
    assert me["username"] == "budi" and me["role"] == "user"
    r = client.put("/me", headers=h, json={"full_name": "Budi Santoso", "daily_goal_min": 90})
    assert r.status_code == 200 and r.json()["daily_goal_min"] == 90


def test_register_duplikat_dan_login_salah(client):
    register_and_login(client)
    r = client.post("/auth/register", json={"email": "budi@contoh.com", "username": "budi", "password": "rahasia123"})
    assert r.status_code == 400
    r = client.post("/auth/login", json={"identifier": "budi", "password": "salah-total"})
    assert r.status_code == 401


def test_endpoint_wajib_token(client):
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers={"Authorization": "Bearer token-palsu"}).status_code == 401
    assert client.get("/devices").status_code == 401


def test_klaim_perangkat_dan_isolasi_pemilik(client):
    h1 = register_and_login(client, "budi")
    h2 = register_and_login(client, "sari")
    r = client.post("/devices/claim", headers=h1, json={"device_code": "fl-01", "claim_secret": "SALAH"})
    assert r.status_code == 400
    r = client.post("/devices/claim", headers=h1, json={"device_code": "fl-01", "claim_secret": "FL01-PAIR", "name": "Lampu Budi"})
    assert r.status_code == 200
    assert [d["device_code"] for d in client.get("/devices", headers=h1).json()] == ["fl-01"]
    # Pengguna lain tidak boleh mengklaim atau melihat lampu milik Budi
    r = client.post("/devices/claim", headers=h2, json={"device_code": "fl-01", "claim_secret": "FL01-PAIR"})
    assert r.status_code == 400
    assert client.get("/devices/fl-01/live", headers=h2).status_code == 403


def test_alur_live_mqtt_prediksi_dan_sesi(client):
    h = register_and_login(client)
    client.post("/devices/claim", headers=h, json={"device_code": "fl-01", "claim_secret": "FL01-PAIR"})

    live = client.get("/devices/fl-01/live", headers=h).json()
    assert live["online"] is False and live["prediction"] is None

    kirim_mqtt(client, "status", {"device": "fl-01", "state": "FOCUS", "remaining_s": 1400, "demo": False})
    pred = kirim_mqtt(
        client,
        "telemetry",
        {"device": "fl-01", "state": "FOCUS", "distance_cm": 52.0, "distance_std": 0.8, "distance_delta": -2.0,
         "light_pct": 75, "dock": True, "ml_source": "none"},
    )
    assert pred is not None and pred["source"] == "mqtt_live"

    live = client.get("/devices/fl-01/live", headers=h).json()
    assert live["online"] is True
    assert live["in_session"] is True
    assert live["prediction"]["label"] in {"OPTIMAL_FOCUS", "LOW_LIGHT_RISK", "DISTRACTED", "AWAY"}
    assert "_recv_epoch" not in live["telemetry"]

    # Prediksi live tersimpan ke riwayat milik pemilik lampu
    preds = client.get("/predictions", headers=h).json()
    assert len(preds) == 1 and preds[0]["source"] == "mqtt_live"

    kirim_mqtt(client, "event", {"device": "fl-01", "type": "AWAY_START", "by": "ml"})
    ev = client.get("/devices/fl-01/events", headers=h).json()
    assert ev[0]["by"] == "ml"

    now = int(time.time())
    kirim_mqtt(
        client,
        "session",
        {"device": "fl-01", "session_id": "s-001", "start_ts": now - 1500, "end_ts": now, "target_s": 1500,
         "focus_s": 1500, "completion_ratio": 1.0, "result": "SELESAI", "end_reason": "waktu_habis",
         "away_count": 1, "away_total_s": 20, "dock_lift_count": 0, "avg_light_raw": 1800, "baseline_cm": 52},
    )
    sesi = client.get("/sessions", headers=h).json()
    assert len(sesi) == 1 and sesi[0]["result"] == "SELESAI" and sesi[0]["focus_min"] == 25.0

    r = client.post(f"/sessions/{sesi[0]['id']}/reflection", headers=h,
                    json={"end_tag": "lancar", "book_title": "Fisika Dasar", "pages_read": 12})
    assert r.status_code == 200
    assert client.get("/literacy", headers=h).json()[0]["pages_read"] == 12

    stats = client.get("/stats/weekly", headers=h).json()
    assert stats["today_focus_min"] == 25.0 and stats["week_sessions"] == 1
    assert stats["gamification"]["badges"][0]["code"] == "FIRST_FOCUS"


def test_edge_impulse_dari_esp32_dihormati(client):
    h = register_and_login(client)
    client.post("/devices/claim", headers=h, json={"device_code": "fl-01", "claim_secret": "FL01-PAIR"})
    pred = kirim_mqtt(
        client,
        "telemetry",
        {"device": "fl-01", "state": "FOCUS", "distance_cm": 140, "distance_std": 3, "distance_delta": 85,
         "light_pct": 70, "dock": True, "ml_source": "edge", "ml_label": "AWAY", "ml_conf": 0.91},
    )
    assert pred["source"] == "edge_impulse" and pred["label"] == "AWAY"
    live = client.get("/devices/fl-01/live", headers=h).json()
    assert live["prediction"]["model_name"].startswith("Edge Impulse")


def test_perintah_sesi_saat_mqtt_mati(client):
    h = register_and_login(client)
    client.post("/devices/claim", headers=h, json={"device_code": "fl-01", "claim_secret": "FL01-PAIR"})
    r = client.post("/devices/fl-01/session", headers=h, json={"action": "start", "duration_min": 25})
    assert r.status_code == 503
    r = client.post("/devices/fl-01/session", headers=h, json={"action": "set_duration"})
    assert r.status_code == 422


def test_perintah_sesi_terkirim_saat_mqtt_hidup(client):
    h = register_and_login(client)
    client.post("/devices/claim", headers=h, json={"device_code": "fl-01", "claim_secret": "FL01-PAIR"})

    class FakeInfo:
        rc = 0

    class FakeClient:
        def __init__(self):
            self.sent = []

        def publish(self, topic, payload, qos=0):
            self.sent.append((topic, json.loads(payload)))
            return FakeInfo()

    mq = focus_state(client).mqtt
    mq.client = FakeClient()
    mq.conn["connected"] = True
    r = client.post("/devices/fl-01/session", headers=h, json={"action": "start", "duration_min": 25})
    assert r.status_code == 200
    assert mq.client.sent[-1] == ("sic8/focuslamp/fl-01/cmd", {"action": "start", "duration_min": 25})
    r = client.post("/devices/fl-01/session", headers=h, json={"action": "set_mode", "demo": True})
    assert mq.client.sent[-1][1] == {"action": "set_mode", "demo": True}
    mq.client = None
    mq.conn["connected"] = False


def test_predict_simulasi_tidak_menimpa_lampu_asli(client):
    h = register_and_login(client)
    r = client.post("/predict", headers=h, json={"distance_cm": 55, "distance_std": 1, "distance_delta": 0, "light_pct": 10, "dock": True})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "simulation" and body["device_code"] == "sim-budi"
    assert body["sent_to_device"] is None
    assert focus_state(client).mqtt.snapshot("fl-01")["prediction"] is None
    r = client.post("/predict", headers=h, json={"distance_cm": 55, "light_pct": 50, "send_to_device": True, "device_code": "fl-01"})
    assert r.status_code == 404  # belum mengklaim fl-01


def test_model_metrics_dan_gambar(client):
    m = client.get("/model/metrics").json()
    assert m["ready"] is True and "accuracy" in m["metrics"]
    for name in m["images"]:
        r = client.get(f"/model/images/{name}")
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert client.get("/model/images/..%2F.env").status_code == 404


def test_assistant_fallback_grounded_dan_riwayat(client):
    h = register_and_login(client)
    client.post("/predict", headers=h, json={"distance_cm": 55, "distance_std": 1, "distance_delta": 0, "light_pct": 10, "dock": True})
    r = client.post("/assistant/chat", headers=h, json={"question": "Kenapa kondisi saya begini?", "include_context": True})
    body = r.json()
    assert r.status_code == 200
    assert body["provider_used"] == "fallback" and body["ok"] is False
    label = body["context"]["data_sensor_dan_prediksi_terbaru"]["prediksi_kelas_ml"]
    # Akun biasa: bahasa sehari-hari tanpa istilah teknis, tetap dari data nyata (bukan karangan)
    from app.services.llm_service import PLAIN_CLASS
    assert PLAIN_CLASS[label] in body["reply"] and label not in body["reply"]
    assert "cahaya ruanganmu 10%" in body["reply"] and "distance_std" not in body["reply"]
    assert body["context"]["saran_per_hari"]["ok"] is False   # belum ada sesi -> jujur bilang belum cukup
    hist = client.get("/assistant/history", headers=h).json()
    assert hist[0]["role"] == "user" and hist[1]["provider"] == "fallback"


def test_assistant_ollama_lalu_gemini_cadangan(client, monkeypatch):
    h = register_and_login(client)
    llm = focus_state(client).llm
    llm.provider = "ollama"
    llm.gemini_api_key = "kunci-uji"

    monkeypatch.setattr(llm, "_call_ollama", lambda prompt, system=None: "Jawaban dari Ollama")
    r = client.post("/assistant/chat", headers=h, json={"question": "Halo"}).json()
    assert r["provider_used"].startswith("ollama:") and r["reply"] == "Jawaban dari Ollama"

    def ollama_mati(prompt, system=None):
        raise ConnectionError("ollama serve belum jalan")

    monkeypatch.setattr(llm, "_call_ollama", ollama_mati)
    monkeypatch.setattr(llm, "_call_gemini", lambda prompt, system=None: "Jawaban dari Gemini")
    r = client.post("/assistant/chat", headers=h, json={"question": "Halo lagi"}).json()
    assert r["provider_used"].startswith("gemini:") and r["reply"] == "Jawaban dari Gemini"

    llm.gemini_api_key = ""
    r = client.post("/assistant/chat", headers=h, json={"question": "Halo ketiga"}).json()
    # Akun biasa: pesan ramah tanpa detail teknis; admin (dashboard web): alasan teknis lengkap
    assert r["provider_used"] == "fallback" and "tidak tersambung" in r["reply"] and "ollama" not in r["reply"].lower()
    r = client.post("/assistant/chat", headers=admin_headers(client), json={"question": "Halo admin"}).json()
    assert r["provider_used"] == "fallback" and "ollama serve belum jalan" in r["reply"]


def test_rekomendasi_kurang_data_dan_preview(client):
    h = register_and_login(client)
    r = client.get("/recommendation", headers=h).json()
    assert r["ok"] is False and "sesi" in r["pesan"]
    p = client.get("/recommendation/preview", headers=h).json()
    assert p["ok"] is True and p["is_preview"] is True
    assert isinstance(p["durasi_saran_min"], int) and p["poin"]
    assert len(p["kurva_bertahan"]["menit"]) == len(p["kurva_bertahan"]["peluang"])


def test_admin_rbac_daftar_perangkat_dan_audit(client):
    hu = register_and_login(client)
    assert client.get("/admin/overview", headers=hu).status_code == 403
    ha = admin_headers(client)
    ov = client.get("/admin/overview", headers=ha).json()
    assert ov["total_users"] == 2 and ov["ml_ready"] is True

    r = client.post("/admin/devices", headers=ha, json={"device_code": "fl-02", "name": "Lampu Lab"})
    assert r.status_code == 201
    secret = r.json()["claim_secret"]
    assert client.post("/devices/claim", headers=hu, json={"device_code": "fl-02", "claim_secret": secret}).status_code == 200

    r = client.post("/admin/devices/fl-02/unclaim", headers=ha)
    assert r.status_code == 200
    assert client.get("/devices", headers=hu).json() == []

    users = client.get("/admin/users", headers=ha).json()
    budi = next(u for u in users if u["username"] == "budi")
    assert client.patch(f"/admin/users/{budi['id']}", headers=ha, json={"is_active": False}).status_code == 200
    assert client.get("/me", headers=hu).status_code == 403  # token lama ikut diblokir

    aksi = {row["aksi"] for row in client.get("/admin/audit", headers=ha).json()}
    assert {"REGISTER_DEVICE", "FORCE_UNCLAIM_DEVICE", "UPDATE_USER"} <= aksi
    csv = client.get("/admin/export/sessions.csv", headers=ha)
    assert csv.status_code == 200 and "user_hash" in csv.text.splitlines()[0]


def test_admin_tidak_bisa_menonaktifkan_diri_sendiri(client):
    ha = admin_headers(client)
    me = client.get("/me", headers=ha).json()
    assert client.patch(f"/admin/users/{me['id']}", headers=ha, json={"is_active": False}).status_code == 400
