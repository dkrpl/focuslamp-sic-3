"""Focus Shield lewat push: HP dibangunkan saat sesi fokus mulai/selesai, walau aplikasinya sudah ditutup."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.firebase_auth import MemoryAuthProvider  # noqa: E402
from app.services.firebase_bridge import FirebaseBridge  # noqa: E402
from app.services.firebase_db_service import FirebaseDBService  # noqa: E402
from app.services.firebase_store import MemoryRtdbStore  # noqa: E402
from app.services import push_service  # noqa: E402
from app.services.push_service import OFF_TTL_SEC, ON_TTL_SEC, ShieldPusher, TokenInvalid  # noqa: E402

TOKEN = "dX1_abc:APA91bH-token-andi-0123456789"


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", "Uji-Admin-Push-9")
    d = FirebaseDBService(MemoryRtdbStore(), MemoryAuthProvider(), data_dir=tmp_path)
    d._write({"devices/fl-01/owner_uid": "andi", f"push_tokens/andi/{TOKEN}": {"platform": "android"}})
    return d


@pytest.fixture()
def kirim():
    sent: list[tuple[str, dict, int]] = []
    return sent, (lambda token, data, ttl: sent.append((token, data, ttl)))


def test_push_hanya_saat_status_sesi_berubah(db, kirim):
    sent, fn = kirim
    p = ShieldPusher(db, fn, background=False)
    assert not p.update("fl-01", False)                 # dashboard baru nyala, lampu diam: tidak kirim apa-apa
    assert p.update("fl-01", True)                      # sesi mulai -> HP disenyapkan
    assert not p.update("fl-01", True)                  # telemetry berikutnya tidak mengirim ulang
    assert p.update("fl-01", False)                     # sesi selesai -> Jangan Ganggu dimatikan
    assert [(s[1]["in_session"], s[2]) for s in sent] == [("1", ON_TTL_SEC), ("0", OFF_TTL_SEC)]
    assert sent[0][0] == TOKEN and sent[0][1]["type"] == "focus_shield" and sent[0][1]["device"] == "fl-01"
    assert all(isinstance(v, str) for v in sent[0][1].values())   # FCM: nilai data wajib teks


def test_lampu_tanpa_pemilik_dan_mode_simulasi_tidak_dikirim(db, kirim):
    sent, fn = kirim
    p = ShieldPusher(db, fn, background=False)
    p.update("fl-09", True)                             # belum diklaim siapa pun
    assert not p.update("sim-andi", True)               # Mode Simulasi di dashboard bukan sesi sungguhan
    assert sent == []
    assert not ShieldPusher(db, None).update("fl-01", True)   # push dimatikan / bukan Firebase asli


def test_token_kedaluwarsa_dihapus(db):
    def fn(token, data, ttl):
        raise TokenInvalid("UNREGISTERED")

    ShieldPusher(db, fn, background=False).update("fl-01", True)
    assert not db.mirror.children("push_tokens/andi")


def test_gagal_sementara_dicoba_ulang(db, monkeypatch):
    monkeypatch.setattr(push_service, "RETRY_WAITS", (0.0, 0.0, None))
    calls = []

    def fn(token, data, ttl):
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("internet putus")

    p = ShieldPusher(db, fn, background=False)
    p.update("fl-01", True)
    assert len(calls) == 3 and p.sent == 1 and p.last_error is None
    assert db.mirror.children("push_tokens/andi")       # token tetap disimpan


def test_jembatan_mengirim_push_dan_mematikan_saat_lampu_putus(db, kirim):
    sent, fn = kirim
    live = {"in_session": True, "online": True, "state": "FOCUS"}

    class Mqtt:  # tiruan minimal FocusMqttWorker
        conn = {"connected": True}
        event_history: list = []
        persist_gate = on_update = None

        def __init__(self):
            import threading
            self.lock = threading.Lock()

    bridge = FirebaseBridge(db, Mqtt(), live_fn=lambda code: dict(live, device_code=code), name="Laptop",
                            start_threads=False, pusher=ShieldPusher(db, fn, background=False))
    assert bridge.is_leader
    bridge.publish_live("fl-01")
    bridge.publish_live("fl-01")
    assert [s[1]["in_session"] for s in sent] == ["1"]
    live["online"] = False                              # lampu mati di tengah sesi: tidak ada data baru lagi
    bridge.check_shield_timeouts()
    assert [s[1]["in_session"] for s in sent] == ["1", "0"]
