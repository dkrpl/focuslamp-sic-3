"""Saran untuk pengguna aplikasi: prediksi per hari + bahasa sehari-hari tanpa istilah teknis."""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.analytics_service import jadwal_per_hari  # noqa: E402
from app.services.llm_service import FocusLLMAssistant, build_grounded_context  # noqa: E402

WIB = timezone(timedelta(hours=7))


def sesi_contoh() -> pd.DataFrame:
    """Kasus yang SAMA dipakai di android-app CoreSelfTest (Advice.schedule) supaya hasil HP = server."""
    rows = []
    senin = datetime(2026, 11, 2, 19, 10, tzinfo=WIB)
    for minggu in range(3):
        for hari, menit, hasil, jam in [(0, 25, "SELESAI", 19), (0, 25, "SELESAI", 20), (5, 10, "END_PAKSA", 9),
                                        (5, 15, "SELESAI", 9), (2, 20, "SELESAI", 16)]:
            t = senin.replace(hour=jam) + timedelta(days=7 * minggu + hari)
            rows.append({"start_ts": int(t.timestamp()), "focus_s": menit * 60, "target_s": 1500, "result": hasil, "demo": False})
    rows.append({"start_ts": int(senin.timestamp()), "focus_s": 60, "target_s": 60, "result": "SELESAI", "demo": True})
    return pd.DataFrame(rows)


def test_jadwal_per_hari_dari_riwayat_sendiri():
    j = jadwal_per_hari(sesi_contoh(), today=date(2026, 11, 30))
    hari = {h["hari"]: h for h in j["hari"]}
    assert j["ok"] and j["umum"] == {"menit": 20, "jam": 9}
    assert (hari["Senin"]["menit"], hari["Senin"]["jam"], hari["Senin"]["sesi"]) == (25, 19, 6)  # sesi demo tidak dihitung
    assert (hari["Sabtu"]["menit"], hari["Sabtu"]["jam"], hari["Sabtu"]["tuntas_pct"]) == (10, 9, 50)
    assert hari["Rabu"]["menit"] == 20 and not hari["Selasa"]["cukup_data"]
    assert j["hari_terbaik"] == "Senin"
    assert j["teks"][0] == "Senin: belajar 25 menit, sekitar jam 19.00."
    assert j["teks"][-1].startswith("Hari lain: mulai dengan 20 menit")


def test_jadwal_jujur_saat_data_belum_cukup():
    assert jadwal_per_hari(pd.DataFrame())["ok"] is False
    sedikit = sesi_contoh().head(2)
    j = jadwal_per_hari(sedikit, today=date(2026, 11, 30))
    assert j["ok"] is False and "minimal 3" in j["pesan"]


def test_bahasa_pengguna_tanpa_istilah_teknis():
    llm = FocusLLMAssistant(provider="disabled")
    pred = {"label": "DISTRACTED", "confidence": 0.9, "source": "mqtt_live",
            "features": {"distance_cm": 48.0, "distance_std": 9.1, "distance_delta": -12.0, "light_pct": 64, "dock": False},
            "actuator": {"lamp_action": "Kuning berkedip", "oled_text": "AI:TERGANGGU"}}
    ctx = build_grounded_context(pred, None, None)
    ctx["saran_per_hari"] = jadwal_per_hari(sesi_contoh(), today=date(2026, 11, 30))
    reply = llm.ask("Kenapa aku begini?", ctx, audience="user")["reply"]
    for istilah in ("DISTRACTED", "distance_std", "LDR", "HC-SR04", "confidence", "model ML", "MQTT"):
        assert istilah not in reply
    assert "sedang terganggu" in reply and "90%" in reply and "cahaya ruanganmu 64%" in reply
    assert "HP-mu tidak di dock" in reply and "Senin: belajar 25 menit" in reply

    kosong = llm.ask("Kenapa aku begini?", build_grounded_context(None, None, None), audience="user")["reply"]
    assert "belum masuk" in kosong                      # jujur bila data belum ada
    admin = llm.ask("Jelaskan", ctx, audience="admin")["reply"]
    assert "DISTRACTED" in admin and "distance_std" in admin   # admin tetap dapat detail teknis
