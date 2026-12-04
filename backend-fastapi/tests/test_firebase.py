"""Tes khusus database Firebase (memakai tiruan RTDB & Auth di memori, tanpa internet)."""
import time
from pathlib import Path

import pytest

from app.services import firebase_db_service as fdb
from app.services.firebase_auth import MemoryAuthProvider
from app.services.firebase_db_service import FirebaseDBService
from app.services.firebase_store import MemoryRtdbStore, tree_get


@pytest.fixture()
def env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", "Uji-Admin-Firebase-9")
    monkeypatch.setenv("DEVICE_CODE", "fl-01")
    monkeypatch.setenv("DEFAULT_DEVICE_CLAIM_SECRET", "FL01-PAIR")
    store, auth = MemoryRtdbStore(), MemoryAuthProvider()
    db = FirebaseDBService(store, auth, data_dir=tmp_path)
    return db, store, auth


def _session(dev="fl-01", sid="s-1", focus=1200, result="SELESAI"):
    now = int(time.time())
    return {"device": dev, "session_id": sid, "start_ts": now - 1500, "end_ts": now, "target_s": 1500,
            "focus_s": focus, "completion_ratio": focus / 1500, "result": result, "queued": True}


def test_rbac_isolasi_dan_sesi_tidak_dobel(env):
    db, store, auth = env
    ok, _, admin = db.authenticate("admin", "Uji-Admin-Firebase-9")
    assert ok and admin["role"] == "admin"
    _, _, u1 = db.register_user("u1@example.com", "user1", "pass1234", "User Satu")
    _, _, u2 = db.register_user("u2@example.com", "user2", "pass1234", "User Dua")
    assert db.register_user("u1@example.com", "lain", "pass1234", "X")[0] is False   # email dobel
    assert db.register_user("x@example.com", "user1", "pass1234", "X")[0] is False   # username dobel

    ok, _, secret = db.admin_register_device(admin["id"], "fl-02", "Lampu Lab")
    assert db.claim_device(u1["id"], "fl-02", secret)[0] is True
    assert db.claim_device(u2["id"], "fl-02", secret)[0] is False
    assert db.claim_device(u2["id"], "fl-01", "SALAH")[0] is False
    assert tree_get(store.data, f"user_devices/{u1['id']}/fl-02") is True

    db.save_focus_session(_session("fl-02", "fl-02-999"))
    db.save_focus_session(_session("fl-02", "fl-02-999", focus=1300))  # dikirim ulang dari antrean ESP32
    df = db.get_user_sessions_df(u1["id"])
    assert len(df) == 1 and int(df.iloc[0]["focus_s"]) == 1300
    assert db.get_user_sessions_df(u2["id"]).empty

    # Suspend → login web ditolak DAN akun Firebase Auth ikut nonaktif (Android ikut ditolak)
    assert db.admin_update_user(admin["id"], u2["id"], is_active=False)[0]
    assert db.authenticate("user2", "pass1234")[0] is False
    assert auth.users[u2["id"]]["disabled"] is True
    assert db.admin_update_user(admin["id"], admin["id"], is_active=False)[0] is False


def test_password_tidak_pernah_disimpan_di_database(env):
    db, store, _ = env
    db.register_user("rahasia@example.com", "rahasia", "PasswordUnik777", "R")
    assert "PasswordUnik777" not in repr(store.data)
    assert "password" not in repr(store.data).lower()


def test_data_tetap_aman_saat_internet_putus(env):
    db, store, _ = env
    _, _, u = db.register_user("a@example.com", "andi", "pass1234", "Andi")
    db.claim_device(u["id"], "fl-01", "FL01-PAIR")
    store.fail_writes = True
    db.save_focus_session(_session(sid="offline-1"))
    assert db.pending_sync_count() == 1
    assert "menunggu" in db.active_backend_label()
    assert len(db.get_user_sessions_df(u["id"])) == 1          # dashboard tetap menampilkan data
    assert tree_get(store.data, f"sessions/{u['id']}") is None  # Firebase belum menerima
    assert db.flush_pending()[0] == 0                           # masih putus → tetap di antrean
    store.fail_writes = False
    n, _ = db.flush_pending()
    assert n == 1 and db.pending_sync_count() == 0
    assert tree_get(store.data, f"sessions/{u['id']}/fl-01-offline-1/focus_s") == 1200


def test_perubahan_dari_android_langsung_terbaca(env):
    db, store, auth = env
    _, _, u = db.register_user("b@example.com", "budi", "pass1234", "Budi")
    # Android menulis langsung ke Firebase (bukan lewat server)
    store.update("/", {f"users/{u['id']}/full_name": "Budi Android", f"users/{u['id']}/daily_goal_min": 90})
    me = db.get_user(u["id"])
    assert me["full_name"] == "Budi Android" and me["daily_goal_min"] == 90

    # Akun yang dibuat dari Android (tanpa profil) tetap bisa login di web dengan email
    uid = auth.create_user("citra@example.com", "pass1234", "Citra")
    ok, _, prof = db.authenticate("citra@example.com", "pass1234")
    assert ok and prof["id"] == uid and prof["role"] == "user"
    assert db.authenticate(prof["username"], "pass1234")[0]   # username otomatis juga bisa dipakai


def test_prediksi_dibatasi_supaya_kuota_gratis_aman(env, monkeypatch):
    db, store, _ = env
    monkeypatch.setattr(fdb, "MAX_PREDICTIONS_PER_DEVICE", 50)
    monkeypatch.setattr(fdb, "PRUNE_TO", 40)
    feat = {"distance_cm": 55, "distance_std": 1, "distance_delta": 0, "light_pct": 70, "dock": True}
    for _ in range(100):
        db.save_prediction("fl-01", "OPTIMAL_FOCUS", 0.9, "mqtt_live", feat)
    assert len(tree_get(store.data, "predictions/fl-01")) <= 50


def test_detak_lampu_tidak_membanjiri_firebase(env):
    db, store, _ = env
    writes = []
    orig = store.update
    store.update = lambda path, upd: (writes.append(upd), orig(path, upd))[1]
    for _ in range(20):
        db.update_device_heartbeat("fl-01", state="FOCUS", is_demo=False)
    assert len(writes) == 1                       # 20 detak, cukup 1 tulisan
    db.update_device_heartbeat("fl-01", state="AWAY", is_demo=False)
    assert len(writes) == 2                       # status berubah → langsung ditulis
    assert db.list_user_devices("x") == [] and tree_get(store.data, "devices/fl-01/last_state") == "AWAY"


def test_masuk_pakai_email_atau_username(env, tmp_path):
    """Android mencari email dari login_names/{username}; web memakai mirror. Keduanya harus konsisten."""
    db, store, auth = env
    _, _, u = db.register_user("Sari@Example.com", "sari", "pass1234", "Sari")
    assert tree_get(store.data, "login_names/sari") == "sari@example.com"
    assert tree_get(store.data, "login_names/admin") == "admin@focuslamp.local"
    assert db.authenticate("sari", "pass1234")[0] and db.authenticate("sari@example.com", "pass1234")[0]
    assert db.authenticate("sari", "salah999")[0] is False

    # Akun lama tanpa login_names (dibuat sebelum fitur ini) dilengkapi otomatis saat dashboard menyala
    store.update("/", {"login_names/sari": None})
    db2 = FirebaseDBService(store, auth, data_dir=tmp_path)
    assert tree_get(store.data, "login_names/sari") == "sari@example.com"
    assert db2.backfill_login_names() == 0      # tidak menulis ulang bila sudah lengkap
