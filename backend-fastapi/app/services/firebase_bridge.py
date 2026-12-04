"""Jembatan Lampu (MQTT) <-> Firebase untuk aplikasi Android.

ESP32 tetap berbicara lewat MQTT (EMQX). Server FocusLamp (Streamlit lokal/Cloud atau FastAPI) yang
menerjemahkan ke Firebase:

  live/{kode}          data terbaru lampu (DITIMPA, bukan ditambah) — dibaca Android secara realtime
  cmd/{kode}/{id}      perintah dari Android: start | stop | set_duration | set_mode
  cmd_result/{kode}/{id}  hasil perintah (berhasil / alasan gagal), dibaca Android
  bridge/status        apakah jembatan menyala, namanya, MQTT tersambung, kapan terakhir aktif
  bridge/lease         "kunci giliran": hanya SATU jembatan aktif menulis data lampu
  chat_req/{uid}/{id}  pertanyaan Tanya AI dari Android → dijawab AI yang sama dengan web (Gemini/Ollama)
  chat_res/{uid}/{id}  jawaban AI untuk Android (riwayatnya juga masuk chat/{uid})
  push_tokens/{uid}    token HP untuk push Focus Shield (Jangan Ganggu otomatis walau aplikasi ditutup)
  claim_req/{uid}/{id} permintaan memakai lampu dari scan QR di aplikasi Android
  claim_res/{uid}/{id} status: waiting_dock (taruh HP di dock dalam 2 menit) -> done | error
  notices/{uid}        pemberitahuan untuk pemilik lama saat lampunya dipindah lewat QR

Kalau laptop dan Streamlit Cloud menyala bersamaan, yang lebih dulu menyala memegang kunci.
Yang lain tetap menampilkan data live untuk penggunanya sendiri, tetapi tidak menulis ke Firebase
dan tidak mengirim perintah aktuator ke ESP32 (supaya tidak dobel). Bila jembatan aktif mati,
yang lain otomatis mengambil alih dalam ±30 detik.
"""
from __future__ import annotations

import os
import secrets
import socket
import threading
import time
from typing import Any, Callable

from .firebase_store import safe_key

LEASE_SEC = 30            # kunci kedaluwarsa bila tidak diperpanjang selama ini
RENEW_SEC = 10            # jembatan aktif memperpanjang kunci & status tiap 10 detik
LIVE_MIN_INTERVAL = 1.0   # live/{kode} ditulis paling sering 1x per detik per lampu
CMD_MAX_AGE_SEC = 120     # perintah lebih tua dari ini tidak dijalankan (mis. dikirim saat jembatan mati)
CMD_POLL_SEC = 0.5
ALLOWED_ACTIONS = {"start", "stop", "set_duration", "set_mode"}
CHAT_MAX_AGE_SEC = 120
CHAT_MAX_LEN = 500
CLAIM_WAIT_SEC = 120      # setelah scan QR, HP harus ditaruh di dock dalam 2 menit
CLAIM_MAX_AGE_SEC = 60    # permintaan scan yang lebih tua dari ini dianggap kedaluwarsa
CLAIM_POLL_SEC = 0.5
TELE_FRESH_SEC = 10       # data dock dianggap valid bila lebih baru dari ini


def _now_ms() -> int:
    return int(time.time() * 1000)


class FirebaseBridge:
    def __init__(
        self,
        db: Any,                                   # FirebaseDBService
        mqtt: Any,                                 # FocusMqttWorker
        live_fn: Callable[[str], dict[str, Any]],  # sama dengan endpoint /devices/{kode}/live
        chat_fn: Callable[[str, str, str | None], dict[str, Any]] | None = None,  # (uid, pertanyaan, kode lampu)
        name: str | None = None,
        start_threads: bool = True,
        pusher: Any = None,                        # ShieldPusher (push Focus Shield ke HP), boleh None
    ):
        self.db = db
        self.mqtt = mqtt
        self.live_fn = live_fn
        self.chat_fn = chat_fn
        self.pusher = pusher
        self._done_chats: set[str] = set()
        self.name = (name or os.environ.get("BRIDGE_NAME", "").strip() or socket.gethostname())[:60]
        self.instance_id = f"{safe_key(self.name)}-{os.getpid()}-{secrets.token_hex(3)}"
        self.is_leader = False
        self.started_ms = _now_ms()
        self._last_live: dict[str, float] = {}
        self._done_cmds: set[str] = set()
        self._claims: dict[str, dict[str, Any]] = {}
        self._done_claims: set[str] = set()
        self._stop = threading.Event()
        self.last_error: str | None = None

        mqtt.persist_gate = lambda: self.is_leader
        mqtt.on_update = self.on_device_update
        self.renew()
        if start_threads:
            threading.Thread(target=self._lease_loop, name="fl-bridge-lease", daemon=True).start()
            threading.Thread(target=self._cmd_loop, name="fl-bridge-cmd", daemon=True).start()
            threading.Thread(target=self._claim_loop, name="fl-bridge-claim", daemon=True).start()
            if chat_fn is not None:  # AI bisa butuh puluhan detik, jadi punya thread sendiri
                threading.Thread(target=self._chat_loop, name="fl-bridge-chat", daemon=True).start()

    # ---------------- kunci giliran & status ----------------
    def renew(self) -> bool:
        now = time.time()

        def take(cur: Any) -> Any:
            if not isinstance(cur, dict) or float(cur.get("expires_at", 0)) < now or cur.get("owner") == self.instance_id:
                return {"owner": self.instance_id, "name": self.name, "expires_at": now + LEASE_SEC,
                        "since_ms": self.started_ms if cur is None or cur.get("owner") != self.instance_id
                        else cur.get("since_ms", self.started_ms)}
            return cur

        try:
            result = self.db.store.transaction("bridge/lease", take)
            was = self.is_leader
            self.is_leader = isinstance(result, dict) and result.get("owner") == self.instance_id
            if self.is_leader:
                self.db.mirror.set("bridge/lease", result)
                self._write_status(online=True)
                if not was:
                    self._done_cmds.clear()
                    self._done_chats.clear()
            self.last_error = None
        except Exception as exc:  # internet putus: anggap bukan pemimpin sampai tersambung lagi
            self.is_leader = False
            self.last_error = f"Gagal memperbarui status jembatan: {exc}"
        return self.is_leader

    def _write_status(self, online: bool) -> None:
        status = {
            "online": online,
            "name": self.name,
            "mqtt_connected": bool(self.mqtt.conn.get("connected")),
            "last_seen_ms": _now_ms(),
            "since_ms": self.started_ms,
            "stale_after_sec": LEASE_SEC + 15,  # Android: anggap mati bila last_seen_ms lebih tua dari ini
        }
        self.db._write({"bridge/status": status})

    def _lease_loop(self) -> None:
        while not self._stop.wait(RENEW_SEC):
            self.renew()
            self.check_shield_timeouts()

    def check_shield_timeouts(self) -> None:
        """Lampu mati/putus di tengah sesi tidak mengirim data lagi; pastikan HP tidak senyap selamanya."""
        if not self.pusher or not self.is_leader:
            return
        for code in self.pusher.active_devices():
            try:
                snap = self.live_fn(code)
                self.pusher.update(code, bool(snap.get("in_session")) and bool(snap.get("online")))
            except Exception:
                pass

    def status_label(self) -> str:
        if self.is_leader:
            return f"Jembatan Firebase aktif ({self.name})"
        lease = self.db.mirror.get("bridge/lease") or {}
        other = lease.get("name") or "perangkat lain"
        return f"Jembatan cadangan — yang aktif: {other}"

    # ---------------- data live untuk Android ----------------
    def on_device_update(self, device_code: str, kind: str) -> None:
        if not self.is_leader or not device_code:
            return
        now = time.time()
        if kind == "telemetry" and now - self._last_live.get(device_code, 0) < LIVE_MIN_INTERVAL:
            return
        self._last_live[device_code] = now
        self.publish_live(device_code)

    def publish_live(self, device_code: str) -> None:
        snap = dict(self.live_fn(device_code))
        snap.pop("server_time_wib", None)
        snap["updated_at_ms"] = _now_ms()
        snap["bridge"] = self.name
        with self.mqtt.lock:
            events = [e for e in self.mqtt.event_history if str(e.get("device", device_code)) == device_code][-8:]
        snap["recent_events"] = [{k: v for k, v in e.items() if not k.startswith("_") or k == "_recv_wib"}
                                 for e in reversed(events)]
        self.db._write({f"live/{safe_key(device_code)}": _firebase_safe(snap)})
        if self.pusher:
            self.pusher.update(device_code, bool(snap.get("in_session")) and bool(snap.get("online")))

    # ---------------- perintah dari Android ----------------
    def _cmd_loop(self) -> None:
        while not self._stop.wait(CMD_POLL_SEC):
            if self.is_leader:
                try:
                    self.process_pending_commands()
                except Exception as exc:
                    self.last_error = f"Gagal memproses perintah Android: {exc}"

    def process_pending_commands(self) -> int:
        if not self.is_leader:  # hanya jembatan aktif yang meneruskan perintah (cegah perintah ganda)
            return 0
        handled = 0
        for code, cmds in self.db.mirror.children("cmd").items():
            if not isinstance(cmds, dict):
                continue
            for cmd_id in sorted(cmds):
                key = f"{code}/{cmd_id}"
                if key in self._done_cmds:
                    continue
                self._done_cmds.add(key)
                ok, msg = self._execute(code, cmds[cmd_id] or {})
                self.db._write({
                    f"cmd/{code}/{cmd_id}": None,
                    f"cmd_result/{code}/{cmd_id}": {"ok": ok, "message": msg, "action": (cmds[cmd_id] or {}).get("action"),
                                                     "by": (cmds[cmd_id] or {}).get("by"), "done_ms": _now_ms()},
                })
                handled += 1
        if len(self._done_cmds) > 2000:
            self._done_cmds = set(list(self._done_cmds)[-500:])
        return handled

    def _execute(self, code: str, cmd: dict[str, Any]) -> tuple[bool, str]:
        action = str(cmd.get("action") or "")
        if action not in ALLOWED_ACTIONS:
            return False, "Perintah tidak dikenal."
        owner = self.db.get_device_owner_id(code)
        if not owner or cmd.get("by") != owner:
            return False, "Kamu bukan pemilik lampu ini."
        try:
            age = time.time() - float(cmd.get("ts", 0)) / 1000.0
        except (TypeError, ValueError):
            age = CMD_MAX_AGE_SEC + 1
        if age > CMD_MAX_AGE_SEC:
            return False, "Perintah kedaluwarsa (dikirim saat jembatan mati). Silakan kirim ulang."
        payload: dict[str, Any] = {"action": action}
        if action in ("start", "set_duration") and cmd.get("duration_min") is not None:
            payload["duration_min"] = max(1, min(180, int(cmd["duration_min"])))
        elif action == "set_duration":
            return False, "Durasi belum diisi."
        if action == "set_mode":
            if not isinstance(cmd.get("demo"), bool):
                return False, "Mode (demo true/false) belum diisi."
            payload["demo"] = cmd["demo"]
        ok, msg = self.mqtt.send_cmd(payload, device_code=code)
        return ok, ("Perintah terkirim ke lampu." if ok else f"Lampu tidak bisa dihubungi: {msg}")

    # ---------------- Tanya AI dari Android ----------------
    def _chat_loop(self) -> None:
        while not self._stop.wait(1.0):
            if self.is_leader:
                try:
                    self.process_chat_requests()
                except Exception as exc:
                    self.last_error = f"Gagal menjawab Tanya AI Android: {exc}"

    def process_chat_requests(self) -> int:
        if not self.is_leader or self.chat_fn is None:
            return 0
        handled = 0
        for uid, reqs in self.db.mirror.children("chat_req").items():
            if not isinstance(reqs, dict):
                continue
            for req_id in sorted(reqs):
                key = f"{uid}/{req_id}"
                if key in self._done_chats:
                    continue
                self._done_chats.add(key)
                req = reqs[req_id] or {}
                res = self._answer(uid, req)
                res["done_ms"] = _now_ms()
                self.db._write({f"chat_req/{uid}/{req_id}": None, f"chat_res/{uid}/{req_id}": _firebase_safe(res)})
                handled += 1
        if len(self._done_chats) > 2000:
            self._done_chats = set(list(self._done_chats)[-500:])
        return handled

    def _answer(self, uid: str, req: dict[str, Any]) -> dict[str, Any]:
        question = str(req.get("question") or "").strip()[:CHAT_MAX_LEN]
        user = self.db.get_user(uid)
        if not user or not user.get("is_active", True):
            return {"ok": False, "reply": "Akun tidak aktif.", "provider": "validation"}
        try:
            age = time.time() - float(req.get("ts", 0)) / 1000.0
        except (TypeError, ValueError):
            age = CHAT_MAX_AGE_SEC + 1
        if age > CHAT_MAX_AGE_SEC:
            return {"ok": False, "reply": "Pertanyaan kedaluwarsa (dikirim saat jembatan mati). Silakan kirim ulang.",
                    "provider": "validation"}
        if not question:
            return {"ok": False, "reply": "Silakan tuliskan pertanyaanmu terlebih dahulu.", "provider": "validation"}
        code = req.get("device_code") or None
        if code and self.db.get_device_owner_id(str(code)) != uid:
            code = None
        try:
            result = self.chat_fn(uid, question, code)
        except Exception as exc:
            return {"ok": False, "reply": f"AI sedang bermasalah: {exc}", "provider": "error"}
        return {"ok": bool(result.get("ok")), "reply": str(result.get("reply", "")),
                "provider": str(result.get("provider_used", ""))}

    # ---------------- pindah lampu lewat scan QR (Android) ----------------
    def _claim_loop(self) -> None:
        while not self._stop.wait(CLAIM_POLL_SEC):
            if self.is_leader:
                try:
                    self.process_claims()
                except Exception as exc:
                    self.last_error = f"Gagal memproses scan QR: {exc}"

    def _dock(self, code: str, now: float) -> bool | None:
        """Status dock terbaru dari telemetry lampu; None bila datanya basi/tidak ada."""
        tele = (self.mqtt.snapshot(code) or {}).get("telemetry") or {}
        if not tele or now - float(tele.get("_recv_epoch") or 0) > TELE_FRESH_SEC:
            return None
        return bool(tele.get("dock"))

    def _resolve(self, uid: str, rid: str, status: str, message: str, **extra: Any) -> None:
        key = f"{uid}/{rid}"
        self._claims.pop(key, None)
        if status != "waiting_dock":
            self._done_claims.add(key)
        res = {"status": status, "message": message, "done_ms": _now_ms(), **extra}
        upd: dict[str, Any] = {f"claim_res/{uid}/{rid}": _firebase_safe(res)}
        if status != "waiting_dock":
            upd[f"claim_req/{uid}/{rid}"] = None  # permintaan selesai: rapikan
        self.db._write(upd)

    def process_claims(self) -> int:
        """Satu putaran: terima scan QR baru, lalu cek apakah HP sudah ditaruh di dock. Kembalikan jumlah yang selesai."""
        now = time.time()
        finished = 0
        for uid, items in (self.db.mirror.children("claim_req") or {}).items():
            for rid, req in (items or {}).items():
                key = f"{uid}/{rid}"
                if key in self._done_claims or key in self._claims:
                    continue
                if (self.db.mirror.get(f"claim_res/{uid}/{rid}") or {}).get("status") in ("done", "error"):
                    self._done_claims.add(key)
                    continue
                finished += self._start_claim(uid, rid, req if isinstance(req, dict) else {}, now)
        for key, c in list(self._claims.items()):
            finished += self._check_claim(c, now)
        return finished

    def _start_claim(self, uid: str, rid: str, req: dict[str, Any], now: float) -> int:
        code = str(req.get("device_code") or "").strip()
        if now * 1000 - float(req.get("ts") or 0) > CLAIM_MAX_AGE_SEC * 1000:
            self._resolve(uid, rid, "error", "Permintaan sudah kedaluwarsa. Scan QR lagi.")
            return 1
        ok, msg = self.db.check_claim_secret(code, str(req.get("secret") or ""))
        if not ok:
            self._resolve(uid, rid, "error", msg)
            return 1
        if self.db.get_device_owner_id(code) == uid:
            self._resolve(uid, rid, "done", "Lampu ini sudah tertaut ke akunmu.", device_code=code)
            return 1
        snap = self.live_fn(code) or {}
        if snap.get("in_session"):
            self._resolve(uid, rid, "error", "Lampu sedang dipakai sesi fokus. Coba lagi setelah sesinya selesai.")
            return 1
        if not snap.get("online"):
            self._resolve(uid, rid, "error", "Lampu belum menyala atau belum tersambung internet. Nyalakan lampu lalu scan lagi.")
            return 1
        dock = self._dock(code, now)
        hint =("Angkat HP yang sedang di dock, lalu taruh HP-mu di dock dalam 2 menit." if dock
                else "Taruh HP-mu di dock lampu dalam 2 menit.")
        self._resolve(uid, rid, "waiting_dock", hint, device_code=code, expires_ms=int((now + CLAIM_WAIT_SEC) * 1000))
        self._claims[f"{uid}/{rid}"] = {"uid": uid, "rid": rid, "code": code, "expires": now + CLAIM_WAIT_SEC,
                                        "seen_free": dock is False}
        return 0

    def _check_claim(self, c: dict[str, Any], now: float) -> int:
        uid, rid, code = c["uid"], c["rid"], c["code"]
        if now > c["expires"]:
            self._resolve(uid, rid, "error", "Waktu 2 menit habis. Scan QR lagi lalu taruh HP di dock.")
            return 1
        if (self.live_fn(code) or {}).get("in_session"):
            self._resolve(uid, rid, "error", "Lampu sedang dipakai sesi fokus. Coba lagi setelah sesinya selesai.")
            return 1
        dock = self._dock(code, now)
        if dock is False:
            c["seen_free"] = True
        elif dock and c["seen_free"]:
            self.db.transfer_device(uid, code)
            name = (self.db.mirror.get(f"devices/{safe_key(code)}") or {}).get("name") or code
            self._resolve(uid, rid, "done", f"Berhasil! {name} sekarang tertaut ke akunmu.", device_code=code)
            self.publish_live(code)
            return 1
        return 0

    # ---------------- berhenti ----------------
    def stop(self) -> None:
        self._stop.set()
        if self.is_leader:
            try:
                self._write_status(online=False)
                # firebase-admin tidak mengizinkan transaction menghapus data, jadi kunci ditandai kedaluwarsa
                self.db.store.transaction("bridge/lease", lambda cur: dict(cur, expires_at=0, released=True)
                                          if isinstance(cur, dict) and cur.get("owner") == self.instance_id else cur)
            except Exception:
                pass
        self.is_leader = False


def _firebase_safe(value: Any) -> Any:
    """Firebase menolak kunci berisi . $ # [ ] / dan nilai NaN; bersihkan sebelum ditulis."""
    if isinstance(value, dict):
        return {safe_key(k): _firebase_safe(v) for k, v in value.items() if v is not None}
    if isinstance(value, (list, tuple)):
        return [_firebase_safe(v) for v in value]
    if isinstance(value, float) and value != value:
        return None
    return value
