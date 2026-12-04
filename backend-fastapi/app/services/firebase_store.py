"""Akses Firebase Realtime Database (RTDB) untuk FocusLamp.

Dua implementasi dengan antarmuka yang sama:
  - FirebaseRtdbStore : Firebase sungguhan (firebase-admin, akun layanan dari .env / Streamlit Secrets).
  - MemoryRtdbStore   : tiruan di memori, hanya untuk pengujian otomatis.

Server menyimpan SALINAN LOKAL seluruh database di memori (`LiveMirror`) yang selalu diperbarui
lewat listener Firebase. Jadi halaman dashboard membaca dari memori (cepat, tidak menghabiskan
kuota unduhan), sedangkan setiap perubahan ditulis ke Firebase. Perubahan dari Android
(mis. ganti nama profil, catatan refleksi) ikut masuk ke salinan lokal secara otomatis.
"""
from __future__ import annotations

import copy
import json
import os
import random
import string
import threading
import time
from pathlib import Path
from typing import Any, Callable

ListenCallback = Callable[[str, str, Any], None]  # (event_type "put"/"patch", path, data)

_PUSH_CHARS = string.digits + string.ascii_uppercase + string.ascii_lowercase
_push_lock = threading.Lock()
_last_push_ms = 0
_push_seq = 0


def push_id() -> str:
    """ID berurutan waktu (urut abjad = urut waktu), mirip push key Firebase."""
    global _last_push_ms, _push_seq
    with _push_lock:
        ms = int(time.time() * 1000)
        if ms == _last_push_ms:
            _push_seq += 1
        else:
            _last_push_ms, _push_seq = ms, 0
        rand = "".join(random.choice(_PUSH_CHARS) for _ in range(5))
        return f"p{ms:013d}{_push_seq:03d}{rand}"


def safe_key(value: str) -> str:
    """Firebase melarang . $ # [ ] / di nama kunci."""
    out = str(value)
    for ch in ".$#[]/":
        out = out.replace(ch, "_")
    return out or "_"


def split_path(path: str) -> list[str]:
    return [p for p in str(path).strip("/").split("/") if p]


def tree_get(tree: dict, path: str) -> Any:
    node: Any = tree
    for part in split_path(path):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _prune(tree: dict, parts: list[str]) -> None:
    """Hapus simpul kosong ke atas (perilaku Firebase: simpul tanpa isi tidak ada)."""
    for i in range(len(parts), 0, -1):
        node = tree_get(tree, "/".join(parts[: i - 1]))
        key = parts[i - 1]
        if isinstance(node, dict) and isinstance(node.get(key), dict) and not node[key]:
            del node[key]
        else:
            break


def tree_set(tree: dict, path: str, value: Any) -> None:
    parts = split_path(path)
    if not parts:
        tree.clear()
        if isinstance(value, dict):
            tree.update(copy.deepcopy(value))
        return
    node = tree
    for part in parts[:-1]:
        nxt = node.get(part)
        if not isinstance(nxt, dict):
            if value is None:
                return
            nxt = node[part] = {}
        node = nxt
    if value is None or (isinstance(value, dict) and not value):
        node.pop(parts[-1], None)
        _prune(tree, parts[:-1])
    else:
        node[parts[-1]] = copy.deepcopy(value)


def tree_update(tree: dict, path: str, updates: dict[str, Any]) -> None:
    base = "/".join(split_path(path))
    for key, val in updates.items():
        tree_set(tree, f"{base}/{key}" if base else key, val)


class LiveMirror:
    """Salinan lokal database Firebase, aman dipakai banyak thread."""

    def __init__(self) -> None:
        self.data: dict[str, Any] = {}
        self.lock = threading.RLock()
        self.loaded = False
        self.last_event_epoch = 0.0

    def get(self, path: str, default: Any = None) -> Any:
        with self.lock:
            val = tree_get(self.data, path)
            return copy.deepcopy(val) if val is not None else default

    def children(self, path: str) -> dict[str, Any]:
        val = self.get(path, {})
        return val if isinstance(val, dict) else {}

    def set(self, path: str, value: Any) -> None:
        with self.lock:
            tree_set(self.data, path, value)

    def update(self, path: str, updates: dict[str, Any]) -> None:
        with self.lock:
            tree_update(self.data, path, updates)

    def apply_event(self, event_type: str, path: str, data: Any) -> None:
        with self.lock:
            if event_type == "put":
                tree_set(self.data, path, data)
            elif event_type == "patch" and isinstance(data, dict):
                tree_update(self.data, path, data)
            self.loaded = True
            self.last_event_epoch = time.time()


# ---------------------------------------------------------------------------
# Firebase sungguhan
# ---------------------------------------------------------------------------
def load_service_account() -> dict[str, Any] | None:
    """Kunci akun layanan dari FIREBASE_SERVICE_ACCOUNT_JSON (isi JSON, cocok untuk Streamlit Secrets)
    atau FIREBASE_SERVICE_ACCOUNT_FILE (path file .json di laptop, relatif ke folder backend-fastapi)."""
    raw = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    if raw and not raw.upper().startswith("ISI_"):
        # strict=False: tetap terbaca walau baris baru di private_key ikut "terurai" saat ditempel di Secrets
        return json.loads(raw, strict=False)
    file_raw = os.environ.get("FIREBASE_SERVICE_ACCOUNT_FILE", "").strip()
    if file_raw and not file_raw.upper().startswith("ISI_"):
        p = Path(file_raw)
        if not p.is_absolute():
            p = Path(__file__).resolve().parents[2] / p
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
        raise FileNotFoundError(f"File akun layanan Firebase tidak ditemukan: {p}")
    return None


class FirebaseRtdbStore:
    """Pembungkus tipis firebase-admin untuk RTDB."""

    def __init__(self, database_url: str, service_account: dict[str, Any] | None, app_name: str = "focuslamp"):
        import firebase_admin
        from firebase_admin import credentials

        self.database_url = database_url.rstrip("/")
        try:
            self.app = firebase_admin.get_app(app_name)
        except ValueError:
            cred = credentials.Certificate(service_account) if service_account else None
            opts = {"databaseURL": self.database_url}
            if not service_account:
                # Emulator lokal (FIREBASE_DATABASE_EMULATOR_HOST) tidak memerlukan kunci
                opts["projectId"] = os.environ.get("FIREBASE_PROJECT_ID", "demo-focuslamp")
            self.app = firebase_admin.initialize_app(cred or _EmulatorCred(), opts, name=app_name)
        self._listener = None

    def _ref(self, path: str = "/"):
        from firebase_admin import db

        return db.reference("/" + "/".join(split_path(path)), app=self.app)

    def get(self, path: str = "/") -> Any:
        return self._ref(path).get()

    def set(self, path: str, value: Any) -> None:
        if value is None:
            self._ref(path).delete()
        else:
            self._ref(path).set(value)

    def update(self, path: str, updates: dict[str, Any]) -> None:
        if updates:
            self._ref(path).update(updates)

    def transaction(self, path: str, fn: Callable[[Any], Any]) -> Any:
        return self._ref(path).transaction(fn)

    def listen(self, path: str, callback: ListenCallback) -> None:
        def _cb(event):  # firebase_admin.db.Event
            callback(event.event_type, event.path, event.data)

        self._listener = self._ref(path).listen(_cb)

    def close(self) -> None:
        if self._listener is not None:
            try:
                self._listener.close()
            except Exception:
                pass
            self._listener = None


def _emulator_cred_class():
    from firebase_admin import credentials
    from google.auth.credentials import AnonymousCredentials

    class EmulatorCred(credentials.Base):
        """Kredensial kosong, khusus emulator Firebase di laptop/pengujian."""

        def get_credential(self):
            return AnonymousCredentials()

    return EmulatorCred


def _EmulatorCred():  # noqa: N802
    return _emulator_cred_class()()


# ---------------------------------------------------------------------------
# Tiruan di memori (pengujian)
# ---------------------------------------------------------------------------
class MemoryRtdbStore:
    """Meniru perilaku dasar RTDB: set/update/get/transaction + listener sinkron."""

    def __init__(self) -> None:
        self.data: dict[str, Any] = {}
        self.lock = threading.RLock()
        self.listeners: list[ListenCallback] = []
        self.fail_writes = False  # untuk menguji antrean saat internet putus

    def get(self, path: str = "/") -> Any:
        with self.lock:
            return copy.deepcopy(tree_get(self.data, path)) if split_path(path) else copy.deepcopy(self.data) or None

    def set(self, path: str, value: Any) -> None:
        if self.fail_writes:
            raise ConnectionError("Firebase tidak bisa dihubungi (simulasi)")
        with self.lock:
            tree_set(self.data, path, value)
        self._emit("put", "/" + "/".join(split_path(path)), copy.deepcopy(value))

    def update(self, path: str, updates: dict[str, Any]) -> None:
        if self.fail_writes:
            raise ConnectionError("Firebase tidak bisa dihubungi (simulasi)")
        with self.lock:
            tree_update(self.data, path, updates)
        self._emit("patch", "/" + "/".join(split_path(path)), copy.deepcopy(updates))

    def transaction(self, path: str, fn: Callable[[Any], Any]) -> Any:
        with self.lock:
            new = fn(copy.deepcopy(tree_get(self.data, path)))
            if new is None:  # sama seperti firebase-admin: transaction tidak boleh menghapus
                raise ValueError("Value must not be none.")
            tree_set(self.data, path, new)
        self._emit("put", "/" + "/".join(split_path(path)), copy.deepcopy(new))
        return new

    def listen(self, path: str, callback: ListenCallback) -> None:
        self.listeners.append(callback)
        callback("put", "/", self.get("/"))

    def _emit(self, event_type: str, path: str, data: Any) -> None:
        for cb in list(self.listeners):
            cb(event_type, path, data)

    def close(self) -> None:
        self.listeners.clear()
