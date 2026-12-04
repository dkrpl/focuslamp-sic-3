"""Focus Shield lewat push: dashboard membangunkan aplikasi Android saat sesi fokus mulai/selesai.

Aplikasi Android menyalakan mode Jangan Ganggu sendiri saat sesi berjalan. Masalahnya, kalau aplikasi
sudah ditutup, ia tidak mendengar perubahan data di Firebase. Karena itu jembatan (dashboard) mengirim
pesan data Firebase Cloud Messaging (FCM, gratis di paket Spark) ke HP pemilik lampu setiap kali status
sesi berubah. Pesan berprioritas tinggi ini membangunkan aplikasi sebentar untuk menyalakan/mematikan
Jangan Ganggu, tanpa notifikasi yang terlihat.

Token HP disimpan aplikasi di push_tokens/{uid}/{token}. Token yang sudah tidak berlaku dihapus otomatis.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from .firebase_store import safe_key

log = logging.getLogger("focuslamp.push")

ON_TTL_SEC = 60        # perintah "nyalakan" tidak berguna bila datang terlambat (sesi mungkin sudah selesai)
OFF_TTL_SEC = 6 * 3600  # perintah "matikan" tetap dikirim walau HP sempat offline, supaya HP tidak senyap terus
RETRY_WAITS: tuple[float | None, ...] = (2.0, 5.0, None)  # 3x percobaan bila internet putus sebentar

# fungsi kirim: (token, data) -> None. Melempar TokenInvalid bila token sudah tidak berlaku.
SendFn = Callable[[str, dict[str, str], int], None]


class TokenInvalid(Exception):
    pass


def fcm_send_fn(app: Any) -> SendFn:
    """Pengirim asli memakai firebase-admin (kredensial service account yang sama dengan database)."""
    from firebase_admin import exceptions, messaging

    def send(token: str, data: dict[str, str], ttl_sec: int) -> None:
        msg = messaging.Message(
            token=token,
            data=data,
            android=messaging.AndroidConfig(priority="high", ttl=ttl_sec, collapse_key=f"shield-{data.get('device', '')}"),
        )
        try:
            messaging.send(msg, app=app)
        except (messaging.UnregisteredError, messaging.SenderIdMismatchError) as exc:
            raise TokenInvalid(str(exc)) from exc
        except exceptions.InvalidArgumentError as exc:
            raise TokenInvalid(str(exc)) from exc

    return send


class ShieldPusher:
    """Mengirim sinyal Focus Shield hanya saat status sesi sebuah lampu BERUBAH (bukan tiap telemetry)."""

    def __init__(self, db: Any, send_fn: SendFn | None, background: bool = True):
        self.db = db
        self.send_fn = send_fn
        self.background = background
        self._last: dict[str, bool] = {}
        self._lock = threading.Lock()
        self.sent = 0
        self.last_error: str | None = None

    @property
    def enabled(self) -> bool:
        return self.send_fn is not None

    def active_devices(self) -> list[str]:
        with self._lock:
            return [c for c, on in self._last.items() if on]

    def update(self, device_code: str, in_session: bool) -> bool:
        """Catat status terbaru; kirim push bila berubah. True bila push dijadwalkan."""
        if not self.enabled or not device_code or device_code.startswith("sim-"):
            return False
        with self._lock:
            prev = self._last.get(device_code)
            self._last[device_code] = in_session
        # Saat dashboard baru menyala dan lampu sedang tidak sesi, tidak perlu mengirim apa pun
        if prev == in_session or (prev is None and not in_session):
            return False
        if self.background:
            threading.Thread(target=self._notify, args=(device_code, in_session), daemon=True,
                             name="fl-push").start()
        else:
            self._notify(device_code, in_session)
        return True

    def _notify(self, device_code: str, in_session: bool) -> None:
        uid = self.db.get_device_owner_id(device_code)
        if not uid:
            return
        tokens = self.db.mirror.children(f"push_tokens/{safe_key(uid)}") or {}
        data = {"type": "focus_shield", "in_session": "1" if in_session else "0", "device": device_code,
                "ts": str(int(time.time() * 1000))}
        ttl = ON_TTL_SEC if in_session else OFF_TTL_SEC
        for token in list(tokens):
            for wait in RETRY_WAITS:
                try:
                    self.send_fn(token, data, ttl)
                    self.sent += 1
                    self.last_error = None
                    break
                except TokenInvalid:
                    self.db._write({f"push_tokens/{safe_key(uid)}/{token}": None})
                    break
                except Exception as exc:  # internet putus sebentar: coba lagi, jangan ganggu jembatan
                    self.last_error = f"Push Focus Shield gagal: {exc}"
                    log.warning(self.last_error)
                    if wait is None:
                        break
                    time.sleep(wait)
