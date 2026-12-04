"""Halaman Rekam Dataset: telemetry MQTT -> baris dataset dengan format yang sama dengan ml/collect_dataset.py."""
import csv
import json

import pytest

from app.config import PROJECT_DIR
from app.services.dataset_recorder import DatasetRecorder, RecorderError
from conftest import admin_headers, register_and_login

TOPIC = "sic8/focuslamp/fl-01/telemetry"


def tele(dist=55.0, std=1.2, delta=0.0, light_raw=2100, light_pct=62, dock=True, state="READY", ts=None):
    """Payload persis seperti publishTelemetry() di firmware."""
    return {"device": "fl-01", "ts": ts or 0, "state": state, "distance_cm": dist, "distance_std": std,
            "distance_delta": delta, "threshold_cm": 95.0, "present": True, "dock": dock, "light_raw": light_raw,
            "light_pct": light_pct, "brightness": 120, "elapsed_s": 0, "remaining_s": 1500, "paused": False,
            "ml_label": "NONE", "ml_conf": 0.0, "ml_source": "none", "demo": False}


@pytest.fixture
def rec(tmp_path):
    return DatasetRecorder(tmp_path / "dataset.csv", PROJECT_DIR)


def read_rows(path):
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_rekam_satu_take_tersimpan_dengan_format_collect_dataset(rec):
    rec.start("fl-01", "OPTIMAL_FOCUS", 5)
    for i in range(7):  # 2 pesan ekstra setelah target tidak ikut tersimpan
        rec.feed("fl-01", tele(dist=50 + i, delta=-5 + i))
    st = rec.status("fl-01")
    assert st["job"]["status"] == "saved" and st["job"]["take_id"] == "OPTIMAL_FOCUS-T01"
    rows = read_rows(rec.path)
    assert len(rows) == 5
    assert list(rows[0].keys()) == rec.cd.CSV_COLUMNS
    assert {r["label"] for r in rows} == {"OPTIMAL_FOCUS"} and {r["take_id"] for r in rows} == {"OPTIMAL_FOCUS-T01"}
    assert rows[0]["dock"] == "1" and rows[0]["light_raw"] == "2100" and rows[0]["distance_delta"] == "-5.0"

    rec.start("fl-01", "OPTIMAL_FOCUS", 5)
    for _ in range(5):
        rec.feed("fl-01", tele())
    assert rec.status("fl-01")["job"]["take_id"] == "OPTIMAL_FOCUS-T02"
    s = rec.summary()
    focus = next(c for c in s["classes"] if c["label"] == "OPTIMAL_FOCUS")
    assert (focus["rows"], focus["takes"], s["total_rows"], s["ready_for_training"]) == (10, 2, 10, False)


def test_kalibrasi_menghitung_ulang_selisih_jarak_di_luar_sesi(rec):
    rec.calibrate("fl-01")
    for d in (50.0, 54.0, 52.0):
        rec.feed("fl-01", tele(dist=d))
    assert rec.status("fl-01")["baseline_cm"] == 52.0
    rec.start("fl-01", "DISTRACTED", 5)
    rec.feed("fl-01", tele(dist=70.0, delta=15.0, state="READY"))   # di luar sesi -> 70 - 52
    rec.feed("fl-01", tele(dist=70.0, delta=4.0, state="FOCUS"))    # di dalam sesi -> nilai firmware dipakai
    recent = rec.status("fl-01")["job"]["recent"]
    assert recent[0]["distance_delta"] == 18.0 and recent[1]["distance_delta"] == 4.0


def test_kalibrasi_dibatasi_seperti_firmware(rec):
    rec.calibrate("fl-01")
    for _ in range(3):
        rec.feed("fl-01", tele(dist=300.0))
    assert rec.status("fl-01")["baseline_cm"] == 150.0


def test_bacaan_rusak_dan_pesan_dobel_tidak_masuk(rec):
    rec.start("fl-01", "AWAY", 5)
    rec.feed("fl-01", tele(dist=999.0))                 # di luar rentang fisik
    rec.feed("fl-01", {"device": "fl-01", "ts": 0})     # kolom sensor tidak lengkap
    rec.feed("fl-01", tele(ts=1_764_000_000))
    rec.feed("fl-01", tele(ts=1_764_000_000))           # terkirim ulang (QoS 1)
    job = rec.status("fl-01")["job"]
    assert job["count"] == 1 and job["rejected"] == 2


def test_batal_tidak_menulis_file_dan_aturan_mulai(rec):
    rec.start("fl-01", "AWAY", 5)
    rec.feed("fl-01", tele())
    with pytest.raises(RecorderError):
        rec.start("fl-01", "AWAY", 5)                    # masih merekam
    st = rec.cancel("fl-01")
    assert st["job"]["status"] == "cancelled" and not rec.path.exists()
    with pytest.raises(RecorderError):
        rec.start("fl-01", "BUKAN_KELAS", 5)
    with pytest.raises(RecorderError):
        rec.start("fl-01", "AWAY", 2)
    rec.calibrate("fl-01")
    with pytest.raises(RecorderError):
        rec.start("fl-01", "AWAY", 5)                    # kalibrasi belum selesai


def test_hapus_take_dan_nomor_take_tidak_bentrok(rec):
    for _ in range(3):
        rec.start("fl-01", "AWAY", 5)
        for _ in range(5):
            rec.feed("fl-01", tele(dist=180.0))
    res = rec.delete_take("AWAY-T02")
    assert res["removed"] == 5 and (rec.path.parent / "dataset.bak.csv").exists()
    assert [t["take_id"] for t in rec.summary()["takes"]] == ["AWAY-T01", "AWAY-T03"]
    rec.start("fl-01", "AWAY", 5)
    for _ in range(5):
        rec.feed("fl-01", tele(dist=180.0))
    assert rec.status("fl-01")["job"]["take_id"] == "AWAY-T04"   # bukan T03 lagi
    with pytest.raises(RecorderError):
        rec.delete_take("AWAY-T99")


def test_api_rekam_dataset_lewat_mqtt(client):
    h = admin_headers(client)
    mqtt = client.app.state.focus.mqtt
    assert client.get("/dataset/summary", headers=h).json()["total_rows"] == 0

    r = client.post("/dataset/recorder/fl-01/calibrate", headers=h)
    assert r.status_code == 200 and r.json()["calibrating"] == {"got": 0, "need": 3}
    for d in (60.0, 61.0, 62.0):
        mqtt.handle_message(TOPIC, json.dumps(tele(dist=d)))
    assert client.get("/dataset/recorder/fl-01", headers=h).json()["baseline_cm"] == 61.0

    r = client.post("/dataset/recorder/fl-01/start", headers=h, json={"label": "LOW_LIGHT_RISK", "samples": 5})
    assert r.status_code == 200 and r.json()["job"]["next_take_id"] == "LOW_LIGHT_RISK-T01"
    assert client.post("/dataset/recorder/fl-01/start", headers=h,
                       json={"label": "AWAY", "samples": 5}).status_code == 409
    for _ in range(5):
        mqtt.handle_message(TOPIC, json.dumps(tele(dist=61.0, light_pct=8, light_raw=300)))
    st = client.get("/dataset/recorder/fl-01", headers=h).json()
    assert st["job"]["status"] == "saved" and st["last_sample"]["light_pct"] == 8

    csv_text = client.get("/dataset/csv", headers=h).text
    assert csv_text.startswith("timestamp_utc,take_id,") and csv_text.count("LOW_LIGHT_RISK-T01") == 5
    assert client.post("/dataset/takes/delete", headers=h, json={"take_id": "LOW_LIGHT_RISK-T01"}).json()["removed"] == 5
    assert client.post("/dataset/recorder/fl-01/start", headers=h,
                       json={"label": "AWAY", "samples": 1}).status_code == 422


def test_api_rekam_dataset_khusus_admin(client):
    h = register_and_login(client)
    assert client.get("/dataset/summary", headers=h).status_code == 403
    assert client.post("/dataset/recorder/fl-01/start", headers=h,
                       json={"label": "AWAY", "samples": 5}).status_code == 403


def test_kartu_sensor_memakai_selisih_hasil_kalibrasi(rec):
    rec.feed("fl-01", tele(dist=60.0, delta=5.0))
    assert rec.status("fl-01")["last_sample"]["distance_delta"] == 5.0
    rec.calibrate("fl-01")
    for _ in range(3):
        rec.feed("fl-01", tele(dist=50.0))
    rec.feed("fl-01", tele(dist=58.0, delta=3.0))
    assert rec.status("fl-01")["last_sample"]["distance_delta"] == 8.0
