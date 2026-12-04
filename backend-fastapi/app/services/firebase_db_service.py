"""Database utama FocusLamp di Firebase Realtime Database (paket gratis Spark).

Fungsi-fungsinya SAMA dengan FocusDBService (SQLite/MySQL), jadi API FastAPI, dashboard Streamlit,
dan pengujian tidak perlu diubah. Pilih lewat `.env` / Streamlit Secrets:  DB_BACKEND=firebase

Struktur data di Firebase (dipakai bersama aplikasi Android):
  users/{uid}                 profil: email, username, full_name, role, is_active, daily_goal_min, created_at
  usernames/{username}        uid  (supaya username unik & bisa dipakai login di web)
  login_names/{username}      email (boleh dibaca per-username, supaya Android bisa masuk pakai username)
  user_devices/{uid}/{kode}   true (daftar lampu milik akun, mudah dibaca Android)
  devices/{kode}              name, owner_uid, last_state, is_demo_mode, last_seen_at, created_at
  device_secrets/{kode}       hash kode pairing (tidak bisa dibaca aplikasi mana pun)
  sessions/{uid}/{id}         riwayat sesi fokus (ditambah, tidak pernah ditimpa)
  predictions/{kode}/{id}     hasil model ML terbaru (dibatasi MAX_PREDICTIONS_PER_DEVICE)
  literacy/{uid}/{id}         catatan bacaan
  chat/{uid}/{id}             riwayat Tanya AI
  audit/{id}                  log tindakan admin

Password TIDAK disimpan di database: Firebase Authentication yang memeriksanya.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from .db_service import hash_secret, new_claim_secret, verify_secret
from .firebase_auth import AuthError
from .firebase_store import LiveMirror, push_id, safe_key

NO_OWNER = "_tanpa_pemilik"
MAX_PREDICTIONS_PER_DEVICE = 3000      # ±1,5 jam data live; yang lebih lama dihapus otomatis
PRUNE_TO = 2500
HEARTBEAT_MIN_INTERVAL_SEC = 15        # jam "terakhir terlihat" ditulis ke Firebase paling sering tiap 15 detik


def _now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _clean(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v is not None}


class FirebaseDBService:
    """Lapisan data FocusLamp di Firebase. Baca dari salinan lokal (cepat), tulis ke Firebase."""

    backend_name = "firebase"

    def __init__(self, store: Any, auth: Any, data_dir: Path | None = None, seed_defaults: bool = True):
        self.store = store
        self.auth = auth
        self.mirror = LiveMirror()
        self.data_dir = data_dir or (Path(__file__).resolve().parents[2] / "data")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.admin_password_file = self.data_dir / "ADMIN_PASSWORD_AWAL.txt"
        self.pending: list[dict[str, Any]] = []     # tulisan yang gagal terkirim (internet putus)
        self.pending_lock = threading.Lock()
        self.last_error: str | None = None
        self._hb: dict[str, tuple[Any, Any, float]] = {}
        self._pred_saves = 0

        # 1) Unduh seluruh isi database sekali (data FocusLamp kecil), 2) pasang listener perubahan
        self.mirror.set("/", store.get("/") or {})
        self.mirror.loaded = True
        try:
            store.listen("/", self.mirror.apply_event)
        except Exception as exc:  # listener gagal → tetap jalan, data lokal diperbarui dari tulisan sendiri
            self.last_error = f"Listener Firebase gagal: {exc}"

        if seed_defaults:
            self.seed_initial_admin_and_device()

    # ====================== TULIS & ANTREAN ======================
    def _write(self, updates: dict[str, Any]) -> bool:
        """Tulis banyak lokasi sekaligus (atomik). Bila gagal, simpan di antrean untuk dikirim ulang."""
        self.mirror.update("/", updates)
        try:
            self.store.update("/", updates)
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = str(exc)
            with self.pending_lock:
                self.pending.append(updates)
            return False

    def active_backend_label(self) -> str:
        n = self.pending_sync_count()
        if n:
            return f"Firebase Realtime Database ({n} data menunggu dikirim)"
        return "Firebase Realtime Database"

    def pending_sync_count(self) -> int:
        with self.pending_lock:
            return len(self.pending)

    def flush_pending(self) -> tuple[int, str]:
        with self.pending_lock:
            items, self.pending = self.pending, []
        sent = 0
        for i, upd in enumerate(items):
            try:
                self.store.update("/", upd)
                sent += 1
            except Exception as exc:
                self.last_error = str(exc)
                with self.pending_lock:
                    self.pending = items[i:] + self.pending
                return sent, f"{sent} data terkirim, sisanya masih menunggu: {exc}"
        return sent, (f"{sent} data tertunda berhasil dikirim ke Firebase." if sent
                      else "Tidak ada data yang menunggu dikirim ke Firebase.")

    # nama lama dipakai endpoint /admin/sync
    flush_pending_to_mysql = flush_pending

    # ====================== SEEDER & AKUN ======================
    def seed_initial_admin_and_device(self) -> None:
        users = self.mirror.children("users")
        if not any(u.get("role") == "admin" for u in users.values()):
            email = os.environ.get("ADMIN_INITIAL_EMAIL", "admin@focuslamp.local").strip().lower()
            username = os.environ.get("ADMIN_INITIAL_USERNAME", "admin").strip().lower()
            name = os.environ.get("ADMIN_INITIAL_FULL_NAME", "FocusLamp Administrator")
            password = os.environ.get("ADMIN_INITIAL_PASSWORD", "").strip()
            generated = not password or password.upper().startswith("ISI_")
            if generated:
                password = secrets.token_urlsafe(9)
            uid = self.auth.find_uid_by_email(email)
            if uid is None:
                uid = self.auth.create_user(email, password, name)
            elif not generated:
                self.auth.update_password(uid, password)  # akun Auth sudah ada: samakan dengan .env
            else:
                generated = False  # akun Auth lama tetap memakai password lamanya
            self._write({
                f"users/{uid}": self._new_profile(email, username, name, role="admin"),
                f"usernames/{safe_key(username)}": uid,
                f"login_names/{safe_key(username)}": email,
            })
            if generated:
                self.admin_password_file.write_text(
                    "Password admin awal FocusLamp (dibuat otomatis karena ADMIN_INITIAL_PASSWORD kosong).\n"
                    f"username: {username}\npassword: {password}\n"
                    "Segera ganti lewat menu Profil, lalu hapus file ini.\n",
                    encoding="utf-8",
                )
                print(f"[ADMIN] Password admin awal dibuat otomatis -> {self.admin_password_file}")

        self.backfill_login_names()

        code = os.environ.get("DEVICE_CODE", "fl-01").strip() or "fl-01"
        if not self.mirror.get(f"devices/{safe_key(code)}"):
            # Kosong = kode acak. Admin lalu membuat QR baru (Panel Admin -> Perangkat) untuk ditempel di lampu.
            secret = os.environ.get("DEFAULT_DEVICE_CLAIM_SECRET", "").strip() or new_claim_secret(code)
            self._write({
                f"devices/{safe_key(code)}": {"name": f"FocusLamp ({code})", "last_state": "IDLE",
                                              "is_demo_mode": False, "created_at": _now_str()},
                f"device_secrets/{safe_key(code)}": hash_secret(secret),
            })

    def backfill_login_names(self) -> int:
        """Akun lama (dibuat sebelum fitur masuk-pakai-username) dilengkapi login_names/{username} -> email."""
        upd: dict[str, Any] = {}
        for uid, u in self.mirror.children("users").items():
            name, email = (u.get("username") or "").strip().lower(), (u.get("email") or "").strip().lower()
            key = safe_key(name)
            if name and email and self.mirror.get(f"usernames/{key}") == uid and self.mirror.get(f"login_names/{key}") != email:
                upd[f"login_names/{key}"] = email
        if upd:
            self._write(upd)
        return len(upd)

    @staticmethod
    def _new_profile(email: str, username: str, full_name: str, role: str = "user") -> dict[str, Any]:
        return {"email": email, "username": username, "full_name": full_name or username, "role": role,
                "is_active": True, "daily_goal_min": 60, "created_at": _now_str()}

    def register_user(self, email: str, username: str, password: str, full_name: str) -> tuple[bool, str, dict | None]:
        email_c = email.strip().lower()
        user_c = username.strip().lower()
        if not email_c or "@" not in email_c:
            return False, "Format email tidak valid.", None
        if len(user_c) < 3:
            return False, "Username minimal 3 karakter.", None
        if len(password) < 6:
            return False, "Password minimal 6 karakter.", None
        if self.mirror.get(f"usernames/{safe_key(user_c)}") or any(
            u.get("email") == email_c for u in self.mirror.children("users").values()
        ):
            return False, "Email atau username sudah terdaftar.", None
        try:
            uid = self.auth.create_user(email_c, password, full_name.strip())
        except AuthError as exc:
            return False, str(exc), None
        profile = self._new_profile(email_c, user_c, full_name.strip() or user_c)
        self._write({f"users/{uid}": profile, f"usernames/{safe_key(user_c)}": uid,
                     f"login_names/{safe_key(user_c)}": email_c})
        return True, "Registrasi berhasil! Silakan login.", self._user_dict(uid, profile)

    def authenticate(self, identifier: str, password: str) -> tuple[bool, str, dict | None]:
        ident = identifier.strip().lower()
        if "@" in ident:
            email = ident
        else:
            uid = self.mirror.get(f"usernames/{safe_key(ident)}")
            email = (self.mirror.get(f"users/{uid}") or {}).get("email") if uid else None
            if not email:
                return False, "Email/username atau password salah.", None
        try:
            uid = self.auth.sign_in(email, password)
        except AuthError as exc:
            return False, str(exc), None
        profile = self.mirror.get(f"users/{uid}")
        if not profile:  # akun dibuat dari Android tanpa profil: lengkapi otomatis
            base = safe_key(email.split("@")[0].lower())
            username = base if not self.mirror.get(f"usernames/{base}") else f"{base}{uid[:4].lower()}"
            profile = self._new_profile(email, username, username)
            self._write({f"users/{uid}": profile, f"usernames/{username}": uid, f"login_names/{username}": email})
        if not profile.get("is_active", True):
            return False, "Akun ini dinonaktifkan oleh administrator.", None
        return True, "Login berhasil.", self._user_dict(uid, profile)

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        profile = self.mirror.get(f"users/{safe_key(user_id)}")
        return self._user_dict(user_id, profile) if profile else None

    def update_profile(self, user_id: str, full_name: str, daily_goal_min: int, new_password: str = "") -> tuple[bool, str]:
        profile = self.mirror.get(f"users/{safe_key(user_id)}")
        if not profile:
            return False, "User tidak ditemukan."
        if new_password.strip():
            if len(new_password.strip()) < 6:
                return False, "Password baru minimal 6 karakter."
            try:
                self.auth.update_password(user_id, new_password.strip())
            except Exception as exc:
                return False, f"Password gagal diganti: {exc}"
        name = full_name.strip() or profile.get("full_name", "")
        self._write({
            f"users/{user_id}/full_name": name,
            f"users/{user_id}/daily_goal_min": max(10, min(600, int(daily_goal_min))),
        })
        self.auth.update_display_name(user_id, name)
        return True, "Profil diperbarui."

    # ====================== PERANGKAT ======================
    def _devices(self) -> dict[str, dict[str, Any]]:
        return self.mirror.children("devices")

    def list_user_devices(self, user_id: str) -> list[dict[str, Any]]:
        return [self._device_dict(c, d) for c, d in sorted(self._devices().items()) if d.get("owner_uid") == user_id]

    def get_device_owner_id(self, device_code: str) -> str | None:
        return (self.mirror.get(f"devices/{safe_key(device_code)}") or {}).get("owner_uid")

    def claim_device(self, user_id: str, device_code: str, claim_secret: str, custom_name: str = "") -> tuple[bool, str]:
        code = device_code.strip()
        key = safe_key(code)
        d = self.mirror.get(f"devices/{key}")
        if not d:
            return False, f"Perangkat `{code}` belum terdaftar oleh Admin."
        if d.get("owner_uid") and d["owner_uid"] != user_id:
            return False, f"Perangkat `{code}` sudah ditautkan ke pengguna lain."
        if not verify_secret(claim_secret.strip(), self.mirror.get(f"device_secrets/{key}") or ""):
            return False, "Kode pairing (claim secret) salah."
        upd: dict[str, Any] = {f"devices/{key}/owner_uid": user_id, f"user_devices/{user_id}/{key}": True}
        if custom_name.strip():
            upd[f"devices/{key}/name"] = custom_name.strip()
        self._write(upd)
        return True, f"Perangkat `{code}` berhasil ditautkan ke akunmu!"

    def unclaim_device(self, user_id: str, device_code: str) -> tuple[bool, str]:
        key = safe_key(device_code)
        if self.get_device_owner_id(device_code) != user_id:
            return False, "Perangkat tidak ditemukan di akun Anda."
        self._write({f"devices/{key}/owner_uid": None, f"user_devices/{user_id}/{key}": None})
        return True, f"Tautan perangkat `{device_code}` dilepas."

    def update_device_heartbeat(self, device_code: str, state: str | None = None, is_demo: bool | None = None) -> None:
        key = safe_key(device_code)
        d = self.mirror.get(f"devices/{key}")
        if not d:
            return
        upd: dict[str, Any] = {f"devices/{key}/last_seen_at": _now_str()}
        if state:
            upd[f"devices/{key}/last_state"] = state
        if is_demo is not None:
            upd[f"devices/{key}/is_demo_mode"] = bool(is_demo)
        prev = self._hb.get(key)
        now = time.time()
        changed = prev is None or prev[0] != (state or prev[0]) or (is_demo is not None and prev[1] != bool(is_demo))
        if changed or now - prev[2] >= HEARTBEAT_MIN_INTERVAL_SEC:
            self._hb[key] = (state or (prev[0] if prev else None), bool(is_demo) if is_demo is not None else
                             (prev[1] if prev else None), now)
            self._write(upd)
        else:
            self.mirror.update("/", upd)  # cukup salinan lokal; Firebase diperbarui di detak berikutnya

    # ====================== SESI, PREDIKSI, LITERASI, CHAT ======================
    def _find_session(self, key: str) -> tuple[str, dict[str, Any]] | None:
        for owner, items in self.mirror.children("sessions").items():
            if isinstance(items, dict) and key in items:
                return owner, items[key]
        return None

    def save_focus_session(self, data: dict[str, Any]) -> str:
        dev_code = str(data.get("device_code") or data.get("device") or "fl-01")
        ext_id = str(data.get("external_session_id") or data.get("session_id") or uuid.uuid4())
        key = safe_key(f"{dev_code}-{ext_id}")
        now = int(datetime.now(timezone.utc).timestamp())
        payload = {
            "user_id": data.get("user_id") or self.get_device_owner_id(dev_code),
            "device_code": dev_code,
            "external_session_id": ext_id,
            "start_ts": int(data.get("start_ts") or now),
            "end_ts": int(data.get("end_ts") or now),
            "target_s": int(data.get("target_s") or 1500),
            "focus_s": int(data.get("focus_s") or 0),
            "completion_ratio": float(data.get("completion_ratio") or 0.0),
            "result": str(data.get("result") or "SELESAI"),
            "end_reason": str(data.get("end_reason") or "waktu_habis"),
            "user_end_tag": data.get("user_end_tag"),
            "user_end_note": data.get("user_end_note"),
            "away_count": int(data.get("away_count") or 0),
            "away_total_s": int(data.get("away_total_s") or 0),
            "first_away_min": data.get("first_away_min"),
            "dock_lift_count": int(data.get("dock_lift_count") or 0),
            "avg_light_raw": int(data.get("avg_light_raw") or 2000),
            "baseline_cm": float(data.get("baseline_cm") or 55.0),
            "is_demo": bool(data.get("is_demo", data.get("demo", False))),
            "was_queued": bool(data.get("was_queued", data.get("queued", False))),
            "created_at": _now_str(),
        }
        found = self._find_session(key)
        if found:  # sesi yang sama dikirim ulang (mis. dari antrean ESP32): perbarui angka akhirnya saja
            owner, _ = found
            upd = {f"sessions/{owner}/{key}/{k}": payload[k] for k in
                   ("focus_s", "completion_ratio", "result", "end_reason", "away_count", "away_total_s", "dock_lift_count")}
            self._write(upd)
        else:
            owner = payload["user_id"] or NO_OWNER
            self._write({f"sessions/{owner}/{key}": _clean(payload)})
        return key

    def save_reflection_and_literacy(
        self,
        user_id: str,
        session_id: str | None,
        end_tag: str | None,
        end_note: str | None,
        book_title: str = "",
        pages_read: int = 0,
        summary_note: str = "",
    ) -> tuple[bool, str]:
        upd: dict[str, Any] = {}
        if session_id and self.mirror.get(f"sessions/{user_id}/{safe_key(session_id)}"):
            base = f"sessions/{user_id}/{safe_key(session_id)}"
            if end_tag:
                upd[f"{base}/user_end_tag"] = end_tag
            if end_note is not None:
                upd[f"{base}/user_end_note"] = end_note.strip()
        if book_title.strip():
            upd[f"literacy/{user_id}/{push_id()}"] = _clean({
                "focus_session_id": session_id,
                "book_title": book_title.strip(),
                "pages_read": max(0, int(pages_read)),
                "summary_note": summary_note.strip() or None,
                "created_at": _now_str(),
            })
        if upd:
            self._write(upd)
        return True, "Catatan refleksi & literasi tersimpan!"

    def save_prediction(
        self,
        device_code: str,
        predicted_label: str,
        confidence_score: float,
        source: str,
        features: dict[str, Any],
        user_id: str | None = None,
    ) -> None:
        key = safe_key(device_code)
        row = _clean({
            "user_id": user_id or self.get_device_owner_id(device_code),
            "label": predicted_label,
            "confidence": float(confidence_score),
            "source": source,
            "distance_cm": float(features.get("distance_cm", 55.0)),
            "distance_std": float(features.get("distance_std", 0.0)),
            "distance_delta": float(features.get("distance_delta", 0.0)),
            "light_pct": int(features.get("light_pct", 50)),
            "dock": bool(features.get("dock", True)),
            "created_at": _now_str(),
        })
        self._write({f"predictions/{key}/{push_id()}": row})
        self._pred_saves += 1
        if self._pred_saves % 100 == 0:
            self.prune_predictions()

    def prune_predictions(self) -> int:
        """Batasi jumlah prediksi per lampu supaya kuota penyimpanan gratis tidak habis."""
        removed = 0
        for code, rows in self.mirror.children("predictions").items():
            if isinstance(rows, dict) and len(rows) > MAX_PREDICTIONS_PER_DEVICE:
                old = sorted(rows)[: len(rows) - PRUNE_TO]
                self._write({f"predictions/{code}/{k}": None for k in old})
                removed += len(old)
        return removed

    def save_chat_log(self, user_id: str, llm_provider: str, prompt: str, reply: str) -> None:
        self._write({f"chat/{user_id}/{push_id()}": {
            "provider": llm_provider, "prompt": prompt, "reply": reply, "created_at": _now_str()}})

    def get_user_sessions_df(self, user_id: str) -> pd.DataFrame:
        rows = sorted(self.mirror.children(f"sessions/{safe_key(user_id)}").items(),
                      key=lambda kv: (kv[1].get("start_ts", 0), kv[0]))
        return pd.DataFrame([self._session_row(k, r) for k, r in rows])

    @staticmethod
    def _session_row(key: str, r: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": key,
            "device": r.get("device_code"),
            "session_id": r.get("external_session_id"),
            "start_ts": int(r.get("start_ts", 0)),
            "end_ts": int(r.get("end_ts", 0)),
            "target_s": int(r.get("target_s", 0)),
            "focus_s": int(r.get("focus_s", 0)),
            "completion_ratio": float(r.get("completion_ratio", 0.0)),
            "result": r.get("result"),
            "end_reason": r.get("end_reason", "none"),
            "user_end_tag": r.get("user_end_tag"),
            "user_end_note": r.get("user_end_note"),
            "away_count": int(r.get("away_count", 0)),
            "away_total_s": int(r.get("away_total_s", 0)),
            "first_away_min": r.get("first_away_min"),
            "dock_lift_count": int(r.get("dock_lift_count", 0)),
            "avg_light_raw": int(r.get("avg_light_raw", 0)),
            "baseline_cm": float(r.get("baseline_cm", 55.0)),
            "demo": bool(r.get("is_demo", False)),
        }

    def get_user_predictions_df(self, user_id: str, limit: int = 200) -> pd.DataFrame:
        rows: list[tuple[str, str, dict[str, Any]]] = []
        for code, items in self.mirror.children("predictions").items():
            if isinstance(items, dict):
                rows += [(k, code, r) for k, r in items.items() if r.get("user_id") == user_id]
        rows.sort(key=lambda t: t[0])
        rows = rows[-limit:] if limit else rows
        return pd.DataFrame([
            {
                "timestamp_wib": r.get("created_at", ""),
                "device_code": code,
                "distance_cm": r.get("distance_cm"),
                "distance_std": r.get("distance_std", 0.0),
                "distance_delta": r.get("distance_delta", 0.0),
                "light_pct": r.get("light_pct"),
                "dock": int(bool(r.get("dock", False))),
                "label": r.get("label"),
                "confidence": r.get("confidence"),
                "source": r.get("source"),
            }
            for _, code, r in rows
        ])

    def get_user_literacy_df(self, user_id: str) -> pd.DataFrame:
        rows = sorted(self.mirror.children(f"literacy/{safe_key(user_id)}").items(), reverse=True)
        return pd.DataFrame([
            {
                "tanggal": str(r.get("created_at", ""))[:16],
                "book_title": r.get("book_title", ""),
                "pages_read": int(r.get("pages_read", 0)),
                "summary_note": r.get("summary_note") or "-",
            }
            for _, r in rows
        ])

    def get_user_chat_history(self, user_id: str, limit: int = 30) -> list[dict[str, str]]:
        rows = sorted(self.mirror.children(f"chat/{safe_key(user_id)}").items())[-limit:]
        msgs: list[dict[str, str]] = []
        for _, r in rows:
            msgs.append({"role": "user", "content": r.get("prompt", "")})
            msgs.append({"role": "assistant", "content": r.get("reply", ""), "provider": r.get("provider", "")})
        return msgs

    # ====================== ADMIN ======================
    def _all_sessions(self) -> list[tuple[str, dict[str, Any]]]:
        out = []
        for items in self.mirror.children("sessions").values():
            if isinstance(items, dict):
                out += list(items.items())
        return out

    def admin_overview(self) -> dict[str, Any]:
        users = self.mirror.children("users")
        devs = self._devices()
        sessions = self._all_sessions()
        done = sum(1 for _, s in sessions if s.get("result") == "SELESAI")
        preds = sum(len(v) for v in self.mirror.children("predictions").values() if isinstance(v, dict))
        return {
            "total_users": len(users),
            "active_users": sum(1 for u in users.values() if u.get("is_active", True)),
            "total_devices": len(devs),
            "claimed_devices": sum(1 for d in devs.values() if d.get("owner_uid")),
            "total_sessions": len(sessions),
            "completion_rate_pct": round((done / len(sessions) * 100.0) if sessions else 0.0, 1),
            "total_predictions": preds,
            "db_backend": self.active_backend_label(),
            "pending_sqlite_sync": self.pending_sync_count(),
        }

    def admin_list_users(self) -> list[dict[str, Any]]:
        users = sorted(self.mirror.children("users").items(), key=lambda kv: kv[1].get("created_at", ""), reverse=True)
        return [self._user_dict(uid, p) for uid, p in users]

    def _audit(self, admin_id: str, action: str, target_type: str, target_id: str, details: str) -> dict[str, Any]:
        return {f"audit/{push_id()}": {"admin_user_id": admin_id, "action": action, "target_type": target_type,
                                        "target_id": target_id, "details": details, "created_at": _now_str()}}

    def admin_update_user(
        self, admin_id: str, target_user_id: str, is_active: bool | None = None, role: str | None = None
    ) -> tuple[bool, str]:
        if admin_id == target_user_id and (is_active is False or role == "user"):
            return False, "Admin tidak dapat menonaktifkan atau menurunkan role dirinya sendiri."
        profile = self.mirror.get(f"users/{safe_key(target_user_id)}")
        if not profile:
            return False, "Pengguna tidak ditemukan."
        upd: dict[str, Any] = {}
        changes = []
        if is_active is not None:
            upd[f"users/{target_user_id}/is_active"] = bool(is_active)
            changes.append(f"is_active={bool(is_active)}")
            try:
                self.auth.set_disabled(target_user_id, not is_active)  # Android ikut tidak bisa masuk
            except Exception as exc:
                self.last_error = f"Gagal ubah status akun di Firebase Auth: {exc}"
        if role in ("user", "admin"):
            upd[f"users/{target_user_id}/role"] = role
            changes.append(f"role={role}")
        upd.update(self._audit(admin_id, "UPDATE_USER", "user", profile.get("username", target_user_id), ", ".join(changes)))
        self._write(upd)
        return True, f"Pengguna `{profile.get('username')}` berhasil diperbarui."

    def admin_list_devices(self) -> list[dict[str, Any]]:
        users = self.mirror.children("users")
        devs = sorted(self._devices().items(), key=lambda kv: kv[1].get("created_at", ""), reverse=True)
        out = []
        for code, d in devs:
            item = self._device_dict(code, d)
            owner = d.get("owner_uid")
            item["owner_username"] = (users.get(owner) or {}).get("username", "-") if owner else "Belum diklaim"
            out.append(item)
        return out

    def admin_register_device(self, admin_id: str, device_code: str, name: str = "") -> tuple[bool, str, str | None]:
        code = device_code.strip()
        if len(code) < 3:
            return False, "Kode perangkat minimal 3 karakter (contoh: fl-02).", None
        key = safe_key(code)
        if self.mirror.get(f"devices/{key}"):
            return False, f"Perangkat `{code}` sudah terdaftar.", None
        claim_secret = new_claim_secret(code)
        upd = {
            f"devices/{key}": {"name": name.strip() or f"FocusLamp ({code})", "last_state": "IDLE",
                               "is_demo_mode": False, "created_at": _now_str()},
            f"device_secrets/{key}": hash_secret(claim_secret),
        }
        upd.update(self._audit(admin_id, "REGISTER_DEVICE", "device", code, f"name={name.strip() or code}"))
        self._write(upd)
        return True, f"Perangkat `{code}` berhasil didaftarkan!", claim_secret

    def admin_rotate_secret(self, admin_id: str, device_code: str) -> tuple[bool, str, str | None]:
        """Buat kode pairing BARU (untuk dicetak sebagai QR). Kode lama langsung tidak berlaku."""
        key = safe_key(device_code.strip())
        if not self.mirror.get(f"devices/{key}"):
            return False, "Perangkat tidak ditemukan.", None
        secret = new_claim_secret(device_code.strip())
        upd: dict[str, Any] = {f"device_secrets/{key}": hash_secret(secret)}
        upd.update(self._audit(admin_id, "ROTATE_PAIRING", "device", device_code, "kode pairing & QR baru"))
        self._write(upd)
        return True, f"Kode pairing baru untuk `{device_code}` dibuat. Cetak QR-nya lalu tempel di bawah lampu.", secret

    # ====================== PINDAH LAMPU LEWAT QR (Android) ======================
    def check_claim_secret(self, device_code: str, claim_secret: str) -> tuple[bool, str]:
        key = safe_key(device_code.strip())
        if not self.mirror.get(f"devices/{key}"):
            return False, "QR ini bukan milik lampu yang terdaftar."
        if not verify_secret(claim_secret.strip(), self.mirror.get(f"device_secrets/{key}") or ""):
            return False, "QR sudah tidak berlaku. Minta QR terbaru ke admin."
        return True, "ok"

    def transfer_device(self, new_uid: str, device_code: str) -> str | None:
        """Pindahkan lampu ke akun baru; akun lama otomatis terlepas dan diberi pemberitahuan. Kembalikan uid lama."""
        key = safe_key(device_code.strip())
        d = self.mirror.get(f"devices/{key}") or {}
        old = d.get("owner_uid")
        upd: dict[str, Any] = {f"devices/{key}/owner_uid": new_uid, f"user_devices/{new_uid}/{key}": True}
        if old and old != new_uid:
            upd[f"user_devices/{old}/{key}"] = None
            name = (self.mirror.get(f"users/{new_uid}") or {}).get("full_name") or "pengguna lain"
            upd[f"notices/{old}/{push_id()}"] = {
                "type": "lamp_moved", "device_code": device_code, "ts": int(time.time() * 1000),
                "message": f"Lampu {d.get('name') or device_code} sekarang dipakai {name}. "
                           "Scan QR di bawah lampu untuk memakainya kembali.",
            }
        self._write(upd)
        return old

    def admin_force_unclaim_device(self, admin_id: str, device_code: str) -> tuple[bool, str]:
        key = safe_key(device_code)
        d = self.mirror.get(f"devices/{key}")
        if not d:
            return False, "Perangkat tidak ditemukan."
        old = d.get("owner_uid")
        upd: dict[str, Any] = {f"devices/{key}/owner_uid": None}
        if old:
            upd[f"user_devices/{old}/{key}"] = None
        upd.update(self._audit(admin_id, "FORCE_UNCLAIM_DEVICE", "device", device_code, f"previous_owner={old or 'none'}"))
        self._write(upd)
        return True, f"Kepemilikan `{device_code}` berhasil dilepas paksa."

    def admin_export_anonymized_sessions_df(self) -> pd.DataFrame:
        rows = sorted(self._all_sessions(), key=lambda kv: kv[1].get("start_ts", 0))
        return pd.DataFrame([
            {
                "user_hash": hashlib.sha256((r.get("user_id") or "anon").encode()).hexdigest()[:12],
                "device": r.get("device_code"),
                "session_id": r.get("external_session_id"),
                "start_ts": r.get("start_ts"),
                "end_ts": r.get("end_ts"),
                "target_s": r.get("target_s"),
                "focus_s": r.get("focus_s"),
                "completion_ratio": r.get("completion_ratio"),
                "result": r.get("result"),
                "end_reason": r.get("end_reason"),
                "away_count": r.get("away_count"),
                "away_total_s": r.get("away_total_s"),
                "dock_lift_count": r.get("dock_lift_count"),
                "avg_light_raw": r.get("avg_light_raw"),
                "demo": bool(r.get("is_demo", False)),
            }
            for _, r in rows
        ])

    def admin_audit_logs_df(self, limit: int = 100) -> pd.DataFrame:
        users = self.mirror.children("users")
        rows = sorted(self.mirror.children("audit").items(), reverse=True)[:limit]
        return pd.DataFrame([
            {
                "waktu_utc": r.get("created_at", ""),
                "admin": (users.get(r.get("admin_user_id")) or {}).get("username", r.get("admin_user_id")),
                "aksi": r.get("action"),
                "target_tipe": r.get("target_type"),
                "target_id": r.get("target_id"),
                "detail": r.get("details") or "-",
            }
            for _, r in rows
        ])

    # ====================== BENTUK DATA ======================
    @staticmethod
    def _user_dict(uid: str, p: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": uid,
            "email": p.get("email", ""),
            "username": p.get("username", ""),
            "full_name": p.get("full_name") or p.get("username", ""),
            "role": p.get("role", "user"),
            "is_active": bool(p.get("is_active", True)),
            "daily_goal_min": int(p.get("daily_goal_min", 60)),
            "created_at": str(p.get("created_at", ""))[:16],
        }

    @staticmethod
    def _device_dict(code: str, d: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": code,
            "device_code": code,
            "user_id": d.get("owner_uid"),
            "name": d.get("name", "FocusLamp"),
            "last_state": d.get("last_state") or "IDLE",
            "is_demo_mode": bool(d.get("is_demo_mode", False)),
            "last_seen_at": d.get("last_seen_at") or "-",
        }

    def close(self) -> None:
        try:
            self.store.close()
        except Exception:
            pass
