"""Tautkan lampu lewat scan QR di aplikasi: konfirmasi dengan menaruh HP di dock, lampu pindah akun otomatis."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import firebase_bridge  # noqa: E402
from app.services.firebase_auth import MemoryAuthProvider  # noqa: E402
from app.services.firebase_bridge import FirebaseBridge  # noqa: E402
from app.services.firebase_db_service import FirebaseDBService  # noqa: E402
from app.services.firebase_store import MemoryRtdbStore  # noqa: E402


class Mqtt:  # tiruan minimal FocusMqttWorker
    def __init__(self):
        self.conn = {"connected": True}
        self.event_history: list = []
        self.persist_gate = self.on_update = None
        self.lock = threading.Lock()
        self.tele: dict = {}

    def snapshot(self, code):
        return {"telemetry": self.tele.get(code), "status": None, "prediction": None, "conn": self.conn}

    def set_dock(self, code, dock):
        self.tele[code] = {"dock": dock, "_recv_epoch": time.time()}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", "Uji-Admin-QR-9")
    monkeypatch.setenv("DEFAULT_DEVICE_CLAIM_SECRET", "")
    db = FirebaseDBService(MemoryRtdbStore(), MemoryAuthProvider(), data_dir=tmp_path)
    admin = next(uid for uid, u in db.mirror.children("users").items() if u.get("role") == "admin")
    ok, _, secret = db.admin_rotate_secret(admin, "fl-01")
    assert ok and secret.startswith("FL-01-")
    andi = db.register_user("andi@contoh.com", "andi", "Rahasia-123", "Andi Pratama")[2]["id"]
    budi = db.register_user("budi@contoh.com", "budi", "Rahasia-123", "Budi Santoso")[2]["id"]
    live = {"online": True, "in_session": False}
    mqtt = Mqtt()
    bridge = FirebaseBridge(db, mqtt, live_fn=lambda code: dict(live, device_code=code), name="Laptop", start_threads=False)
    return db, bridge, mqtt, live, secret, andi, budi


def scan(db, uid, rid, secret, code="fl-01", ts=None):
    db._write({f"claim_req/{uid}/{rid}": {"device_code": code, "secret": secret, "ts": ts or int(time.time() * 1000)}})


def res(db, uid, rid):
    return db.mirror.get(f"claim_res/{uid}/{rid}") or {}


def test_scan_lalu_taruh_hp_di_dock_memindahkan_lampu(env):
    db, bridge, mqtt, live, secret, andi, budi = env
    mqtt.set_dock("fl-01", False)
    scan(db, andi, "q1", secret)
    bridge.process_claims()
    assert res(db, andi, "q1")["status"] == "waiting_dock"
    bridge.process_claims()
    assert db.get_device_owner_id("fl-01") is None          # belum ditaruh: belum pindah
    mqtt.set_dock("fl-01", True)
    bridge.process_claims()
    assert res(db, andi, "q1")["status"] == "done"
    assert db.get_device_owner_id("fl-01") == andi
    assert db.mirror.get("claim_req/andi") is None or not db.mirror.children(f"claim_req/{andi}")

    # Teman (Budi) meminjam: HP Andi masih di dock -> harus diangkat dulu, baru HP Budi ditaruh
    scan(db, budi, "q2", secret)
    bridge.process_claims()
    assert "Angkat HP" in res(db, budi, "q2")["message"]
    bridge.process_claims()
    assert db.get_device_owner_id("fl-01") == andi
    mqtt.set_dock("fl-01", False)
    bridge.process_claims()
    mqtt.set_dock("fl-01", True)
    bridge.process_claims()
    assert db.get_device_owner_id("fl-01") == budi
    assert "fl-01" not in db.mirror.children(f"user_devices/{andi}")
    notice = list(db.mirror.children(f"notices/{andi}").values())[0]
    assert notice["type"] == "lamp_moved" and "Budi Santoso" in notice["message"]


def test_qr_salah_sesi_berjalan_lampu_mati_dan_waktu_habis(env, monkeypatch):
    db, bridge, mqtt, live, secret, andi, budi = env
    scan(db, andi, "a", "FL-01-SALAH")
    bridge.process_claims()
    assert res(db, andi, "a")["status"] == "error" and "tidak berlaku" in res(db, andi, "a")["message"]

    live["in_session"] = True
    scan(db, andi, "b", secret)
    bridge.process_claims()
    assert "sesi fokus" in res(db, andi, "b")["message"]

    live.update(in_session=False, online=False)
    scan(db, andi, "c", secret)
    bridge.process_claims()
    assert "belum menyala" in res(db, andi, "c")["message"]

    scan(db, andi, "d", secret, ts=int((time.time() - 300) * 1000))
    bridge.process_claims()
    assert "kedaluwarsa" in res(db, andi, "d")["message"]

    live["online"] = True
    mqtt.set_dock("fl-01", False)
    monkeypatch.setattr(firebase_bridge, "CLAIM_WAIT_SEC", -1)   # waktu tunggu langsung habis
    scan(db, andi, "e", secret)
    bridge.process_claims()
    bridge.process_claims()
    assert "Waktu 2 menit habis" in res(db, andi, "e")["message"]
    assert db.get_device_owner_id("fl-01") is None


def test_ganti_kode_pairing_membuat_qr_lama_tidak_berlaku(env):
    db, bridge, mqtt, live, secret, andi, budi = env
    admin = next(uid for uid, u in db.mirror.children("users").items() if u.get("role") == "admin")
    assert db.check_claim_secret("fl-01", secret)[0]
    _, _, baru = db.admin_rotate_secret(admin, "fl-01")
    assert not db.check_claim_secret("fl-01", secret)[0] and db.check_claim_secret("fl-01", baru)[0]
