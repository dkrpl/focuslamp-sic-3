"""Pengujian dashboard: klien API + setiap halaman dijalankan tanpa error terhadap backend asli."""
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from api_client import ApiError, FocusApi

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_api_error_ramah_saat_server_mati():
    def boom(request):
        raise httpx.ConnectError("mati")
    with pytest.raises(ApiError) as e:
        FocusApi(base_url="http://x", transport=httpx.MockTransport(boom)).health()
    assert "backend FastAPI" in e.value.message


def test_api_error_membawa_pesan_detail():
    t = httpx.MockTransport(lambda r: httpx.Response(400, json={"detail": "Kode pairing salah."}))
    with pytest.raises(ApiError) as e:
        FocusApi(base_url="http://x", token="t", transport=t).claim("fl-01", "x")
    assert e.value.message == "Kode pairing salah." and e.value.status == 400


def test_halaman_login_tampil(backend):
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("Dashboard Admin" in m.value for m in at.markdown)


def test_akun_pengguna_diarahkan_ke_aplikasi_android(backend):
    api = FocusApi()
    api.register("deny@contoh.com", "deny", "rahasia123", "Deny Kurniawan")
    api.login("deny", "rahasia123")
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["token"] = api.token
    at.run()
    assert not at.exception, at.exception
    assert any("aplikasi Android" in i.value for i in at.info)
    assert not any("Progres Hari Ini" in m.value for m in at.markdown)


def test_admin_login_dan_semua_halaman(backend):
    user = FocusApi()
    user.register("deny@contoh.com", "deny", "rahasia123", "Deny Kurniawan")
    user.login("deny", "rahasia123")
    user.claim("fl-01", "FL01-PAIR", "Lampu Belajar Deny")
    user.predict(distance_cm=52, distance_std=0.8, distance_delta=-2, light_pct=74, dock=True)
    api = FocusApi()
    api.login("admin", "AdminUji#2026")
    assert [d["device_code"] for d in api.admin_devices()] == ["fl-01"]   # admin memantau semua lampu

    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["token"] = api.token
    at.run()
    assert not at.exception, at.exception
    assert any("Progres Hari Ini" in m.value for m in at.markdown)
    # setiap halaman dirender langsung lewat fungsi render-nya
    for name in ("views.beranda", "views.live", "views.riwayat", "views.model_eval", "views.perangkat", "views.chat",
                 "views.dataset", "views.admin"):
        t = AppTest.from_function(_page_runner, args=(name, api.token), default_timeout=30).run()
        assert not t.exception, (name, t.exception)


def _page_runner(module_name: str, token: str):
    import importlib
    import streamlit as st
    import common
    st.session_state["token"] = token
    st.session_state["user"] = common.api().me()
    for key in ("beranda", "live", "riwayat", "model", "perangkat"):  # halaman tujuan untuk page_link
        common.PAGES.setdefault(key, st.Page(lambda: None, title=key, url_path=key))
    mod = importlib.import_module(module_name)
    (mod.floating if module_name.endswith("chat") else mod.render)()


def test_chat_fallback_dari_dashboard(backend):
    api = FocusApi()
    api.login("admin", "AdminUji#2026")
    res = api.chat("Kenapa kondisiku begini?")
    assert res["provider_used"] == "fallback" and "Fallback" in res["reply"]   # admin: penjelasan teknis


def test_panel_admin_tampil(backend):
    api = FocusApi()
    api.login("admin", "AdminUji#2026")
    t = AppTest.from_function(_page_runner, args=("views.admin", api.token), default_timeout=30).run()
    assert not t.exception, t.exception
    assert any("Panel Admin" in m.value for m in t.markdown)


def test_mode_local_tanpa_server_fastapi(tmp_path, monkeypatch):
    """Mode local: layanan FocusLamp berjalan di dalam proses, tanpa server terpisah."""
    import api_client
    import local_backend

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MQTT_ENABLED", "false")
    monkeypatch.setenv("LLM_PROVIDER", "disabled")
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", "AdminUji#2026")
    monkeypatch.setenv("API_MODE", "local")
    monkeypatch.setattr(api_client, "DEFAULT_TRANSPORT", None)
    monkeypatch.setattr(api_client, "LOCAL_CLIENT", None)
    local_backend._start_local.clear()
    assert local_backend.setup() == "local"
    api = FocusApi(base_url="http://tidak-dipakai:1")
    assert api.health()["status"] == "ok"
    api.register("lokal@contoh.com", "lokal", "rahasia123", "Mode Lokal")
    api.login("lokal", "rahasia123")
    assert api.me()["username"] == "lokal"
    pred = api.predict(distance_cm=140, distance_std=3, distance_delta=85, light_pct=70, dock=True)
    assert pred["label"] in {"OPTIMAL_FOCUS", "LOW_LIGHT_RISK", "DISTRACTED", "AWAY"}
    local_backend._start_local.clear()


def test_halaman_rekam_dataset_admin(backend):
    import json

    api = FocusApi()
    api.login("admin", "AdminUji#2026")
    mqtt = backend.app.state.focus.mqtt
    topic = "sic8/focuslamp/fl-01/telemetry"

    def tele(dist):
        return json.dumps({"device": "fl-01", "state": "READY", "distance_cm": dist, "distance_std": 1.1, "distance_delta": 0.0,
                           "dock": True, "light_raw": 2000, "light_pct": 60, "demo": False})

    # 1) belum ada data dari lampu
    t = AppTest.from_function(_page_runner, args=("views.dataset", api.token), default_timeout=30).run()
    assert not t.exception, t.exception
    assert any("Rekam satu kondisi" in m.value for m in t.markdown)

    # 2) satu rekaman tersimpan, rekaman kedua sedang berjalan
    api.recorder_start("fl-01", "AWAY", 5)
    for _ in range(5):
        mqtt.handle_message(topic, tele(180.0))
    api.recorder_start("fl-01", "OPTIMAL_FOCUS", 10)
    mqtt.handle_message(topic, tele(52.0))
    t = AppTest.from_function(_page_runner, args=("views.dataset", api.token), default_timeout=30).run()
    assert not t.exception, t.exception
    assert any("Merekam 1/10" in (p.proto.text or "") for p in t.get("progress"))
    assert "AWAY-T01" in api.dataset_csv().decode()

    # 3) Panel Admin tetap aman
    t = AppTest.from_function(_page_runner, args=("views.admin", api.token), default_timeout=30).run()
    assert not t.exception, t.exception


def test_tes_tidak_memakai_firebase_asli(backend):
    """Pengaman: database tes harus SQLite sementara, bukan Firebase milik tim."""
    from app.services.db_service import FocusDBService

    db = backend.app.state.focus.db
    assert isinstance(db, FocusDBService) and not getattr(db, "firebase_error", "")
