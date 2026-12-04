"""Database Hibrida MySQL 8 + SQLite Offline Fallback & Multi-User RBAC (Backend FastAPI Stage 3).

Arsitektur:
  - Database utama: MySQL 8.0+ (via SQLAlchemy + PyMySQL) bila MYSQL_ENABLED=true & dapat dijangkau.
  - Fallback offline: SQLite lokal (`backend-fastapi/data/focuslamp_local.db`) selalu aktif sebagai
    mode lokal cepat maupun penampung sementara (`pending_sync_queue`) saat koneksi MySQL hilang,
    lalu dapat di-flush otomatis (FIFO, idempotent upsert) ketika MySQL pulih.
  - Skema tabel disiapkan agar mudah dipakai ulang oleh backend pada tahap pengembangan berikutnya.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import bcrypt
import pandas as pd
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    desc,
    func,
    select,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(190), unique=True, nullable=False, index=True)
    username = Column(String(80), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(150), nullable=False)
    role = Column(String(20), nullable=False, default="user")  # user | admin
    is_active = Column(Boolean, nullable=False, default=True)
    daily_goal_min = Column(Integer, nullable=False, default=60)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Device(Base):
    __tablename__ = "devices"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    device_code = Column(String(64), unique=True, nullable=False, index=True)
    claim_secret_hash = Column(String(255), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    name = Column(String(120), nullable=False, default="FocusLamp")
    last_state = Column(String(32), nullable=True, default="IDLE")
    is_demo_mode = Column(Boolean, nullable=False, default=False)
    last_seen_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class FocusSession(Base):
    __tablename__ = "focus_sessions"
    __table_args__ = (UniqueConstraint("device_code", "external_session_id", name="uq_device_ext_session"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    device_code = Column(String(64), nullable=False, index=True)
    external_session_id = Column(String(100), nullable=False)
    start_ts = Column(Integer, nullable=False)
    end_ts = Column(Integer, nullable=False)
    target_s = Column(Integer, nullable=False)
    focus_s = Column(Integer, nullable=False)
    completion_ratio = Column(Float, nullable=False, default=0.0)
    result = Column(String(32), nullable=False)  # SELESAI | END_PAKSA | DITINGGAL
    end_reason = Column(String(48), nullable=False, default="none")
    user_end_tag = Column(String(80), nullable=True)
    user_end_note = Column(Text, nullable=True)
    away_count = Column(Integer, nullable=False, default=0)
    away_total_s = Column(Integer, nullable=False, default=0)
    first_away_min = Column(Float, nullable=True)
    dock_lift_count = Column(Integer, nullable=False, default=0)
    avg_light_raw = Column(Integer, nullable=False, default=0)
    baseline_cm = Column(Float, nullable=False, default=55.0)
    is_demo = Column(Boolean, nullable=False, default=False)
    was_queued = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class MLPrediction(Base):
    __tablename__ = "ml_predictions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    device_code = Column(String(64), nullable=False, index=True)
    predicted_label = Column(String(40), nullable=False)
    confidence_score = Column(Float, nullable=False)
    source = Column(String(24), nullable=False, default="mqtt_live")
    distance_cm = Column(Float, nullable=False)
    distance_std = Column(Float, nullable=False, default=0.0)
    distance_delta = Column(Float, nullable=False, default=0.0)
    light_pct = Column(Integer, nullable=False)
    dock = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class LiteracyLog(Base):
    __tablename__ = "literacy_logs"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    focus_session_id = Column(String(36), ForeignKey("focus_sessions.id"), nullable=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    book_title = Column(String(200), nullable=False)
    pages_read = Column(Integer, nullable=False, default=0)
    summary_note = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class AIChatLog(Base):
    __tablename__ = "ai_chat_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    llm_provider = Column(String(64), nullable=False)
    user_prompt = Column(Text, nullable=False)
    assistant_reply = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    admin_user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    action = Column(String(80), nullable=False)
    target_type = Column(String(40), nullable=False)
    target_id = Column(String(100), nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class PendingSyncQueue(Base):
    """Tabel khusus SQLite untuk menampung data sementara bila MySQL sedang tidak terjangkau."""
    __tablename__ = "pending_sync_queue"
    id = Column(Integer, primary_key=True, autoincrement=True)
    record_type = Column(String(32), nullable=False)  # session | prediction | literacy | chat
    payload_json = Column(Text, nullable=False)
    synced = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


def new_claim_secret(device_code: str) -> str:
    """Kode pairing acak untuk QR di bawah lampu, mis. FL-01-3F9A12BC."""
    return f"{device_code.strip().upper()}-{secrets.token_hex(4).upper()}"


def hash_secret(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_secret(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def build_mysql_url_from_env() -> str | None:
    enabled = os.environ.get("MYSQL_ENABLED", "false").strip().lower() in ("true", "1", "yes")
    if not enabled:
        return None
    direct = os.environ.get("MYSQL_URL", "").strip()
    if direct:
        return direct
    host = os.environ.get("MYSQL_HOST", "127.0.0.1").strip()
    port = os.environ.get("MYSQL_PORT", "3306").strip()
    user = os.environ.get("MYSQL_USER", "root").strip()
    password = os.environ.get("MYSQL_PASSWORD", "")
    db_name = os.environ.get("MYSQL_DATABASE", "focuslamp_db").strip()
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{db_name}?charset=utf8mb4"


class FocusDBService:
    """Lapisan data hibrida: MySQL 8 utama + SQLite offline fallback & sync queue."""

    def __init__(
        self,
        sqlite_path: Path | None = None,
        mysql_url: str | None = None,
        seed_defaults: bool = True,
    ):
        self.sqlite_path = sqlite_path or (Path(__file__).resolve().parents[2] / "data" / "focuslamp_local.db")
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.admin_password_file = self.sqlite_path.parent / "ADMIN_PASSWORD_AWAL.txt"
        self.sqlite_engine = create_engine(
            f"sqlite:///{self.sqlite_path.as_posix()}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(self.sqlite_engine)
        self.SqliteSession = sessionmaker(bind=self.sqlite_engine, expire_on_commit=False)

        self.mysql_url = mysql_url if mysql_url is not None else build_mysql_url_from_env()
        self.mysql_engine = None
        self.MysqlSession = None
        self.mysql_connected = False
        self.mysql_last_error: str | None = None

        if self.mysql_url:
            self._connect_mysql()

        if seed_defaults:
            self.seed_initial_admin_and_device()

    def _connect_mysql(self) -> bool:
        if not self.mysql_url:
            self.mysql_connected = False
            return False
        try:
            eng = create_engine(self.mysql_url, pool_pre_ping=True, connect_args={"connect_timeout": 4})
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            Base.metadata.create_all(eng)
            self.mysql_engine = eng
            self.MysqlSession = sessionmaker(bind=eng, expire_on_commit=False)
            self.mysql_connected = True
            self.mysql_last_error = None
            return True
        except Exception as exc:
            self.mysql_connected = False
            self.mysql_last_error = str(exc)
            return False

    backend_name = "sqlite"
    firebase_error: str | None = None  # diisi bila DB_BACKEND=firebase tapi gagal tersambung

    def active_backend_label(self) -> str:
        if self.firebase_error:
            return f"SQLite Lokal (Firebase gagal: {self.firebase_error})"
        if self.mysql_connected:
            return "MySQL 8 (Utama)"
        if self.mysql_url:
            return "SQLite Fallback (MySQL terputus)"
        return "SQLite Lokal (MySQL nonaktif)"

    def _get_session(self) -> tuple[Session, bool]:
        """Kembalikan (Session, using_mysql). Jatuh ke SQLite bila MySQL gagal."""
        if self.mysql_connected and self.MysqlSession is not None:
            try:
                s = self.MysqlSession()
                s.execute(text("SELECT 1"))
                return s, True
            except Exception as exc:
                self.mysql_connected = False
                self.mysql_last_error = str(exc)
        return self.SqliteSession(), False

    def _enqueue_for_mysql_sync(self, record_type: str, payload: dict[str, Any]) -> None:
        """Antrekan ke SQLite jika MySQL dikonfigurasi namun sedang offline."""
        if not self.mysql_url:
            return
        with self.SqliteSession() as s:
            s.add(PendingSyncQueue(record_type=record_type, payload_json=json.dumps(payload)))
            s.commit()

    def pending_sync_count(self) -> int:
        with self.SqliteSession() as s:
            return int(
                s.execute(
                    select(func.count()).select_from(PendingSyncQueue).where(PendingSyncQueue.synced.is_(False))
                ).scalar_one()
            )

    def flush_pending_to_mysql(self) -> tuple[int, str]:
        """Sinkronkan seluruh antrean offline SQLite -> MySQL saat koneksi kembali."""
        if not self.mysql_url:
            return 0, "MySQL belum diaktifkan di .env (MYSQL_ENABLED=false)."
        if not self.mysql_connected and not self._connect_mysql():
            return 0, f"MySQL masih belum dapat dijangkau: {self.mysql_last_error}"
        assert self.MysqlSession is not None

        synced_count = 0
        with self.SqliteSession() as sq:
            items = (
                sq.execute(
                    select(PendingSyncQueue)
                    .where(PendingSyncQueue.synced.is_(False))
                    .order_by(PendingSyncQueue.id.asc())
                )
                .scalars()
                .all()
            )
            if not items:
                return 0, "Tidak ada antrean offline yang menunggu sinkronisasi."

            with self.MysqlSession() as my:
                for item in items:
                    data = json.loads(item.payload_json)
                    if item.record_type == "session":
                        self._upsert_session_in_tx(my, data)
                    elif item.record_type == "prediction":
                        my.add(MLPrediction(**data))
                    elif item.record_type == "literacy":
                        my.add(LiteracyLog(**data))
                    elif item.record_type == "chat":
                        my.add(AIChatLog(**data))
                    my.commit()
                    item.synced = True
                    sq.commit()
                    synced_count += 1
        return synced_count, f"{synced_count} data offline berhasil disinkronkan ke MySQL."

    # ====================== SEEDER & AUTH RBAC ======================
    def seed_initial_admin_and_device(self) -> None:
        admin_email = os.environ.get("ADMIN_INITIAL_EMAIL", "admin@focuslamp.local").strip().lower()
        admin_user = os.environ.get("ADMIN_INITIAL_USERNAME", "admin").strip().lower()
        # Password admin awal WAJIB dari .env (tidak ada password bawaan di kode publik).
        # Bila kosong / masih placeholder "ISI_...", dibuat password acak lalu disimpan ke
        # data/ADMIN_PASSWORD_AWAL.txt (folder data/ sudah masuk .gitignore).
        admin_pass = os.environ.get("ADMIN_INITIAL_PASSWORD", "").strip()
        generated_pass = not admin_pass or admin_pass.upper().startswith("ISI_")
        if generated_pass:
            admin_pass = secrets.token_urlsafe(9)
        admin_name = os.environ.get("ADMIN_INITIAL_FULL_NAME", "FocusLamp Administrator")
        default_dev = os.environ.get("DEVICE_CODE", "fl-01").strip() or "fl-01"
        default_secret = os.environ.get("DEFAULT_DEVICE_CLAIM_SECRET", "").strip() or new_claim_secret(default_dev)

        s, _ = self._get_session()
        try:
            exists_admin = s.execute(select(User).where(User.role == "admin")).scalars().first()
            if not exists_admin:
                s.add(
                    User(
                        email=admin_email,
                        username=admin_user,
                        password_hash=hash_secret(admin_pass),
                        full_name=admin_name,
                        role="admin",
                        is_active=True,
                    )
                )
                s.commit()
                if generated_pass:
                    self.admin_password_file.write_text(
                        "Password admin awal FocusLamp (dibuat otomatis karena ADMIN_INITIAL_PASSWORD "
                        "di .env kosong).\n"
                        f"username: {admin_user}\npassword: {admin_pass}\n"
                        "Segera ganti lewat menu Profil, lalu hapus file ini.\n",
                        encoding="utf-8",
                    )
                    print(f"[ADMIN] Password admin awal dibuat otomatis -> {self.admin_password_file}")

            exists_dev = s.execute(select(Device).where(Device.device_code == default_dev)).scalars().first()
            if not exists_dev:
                s.add(
                    Device(
                        device_code=default_dev,
                        claim_secret_hash=hash_secret(default_secret),
                        name=f"FocusLamp ({default_dev})",
                    )
                )
                s.commit()
        finally:
            s.close()

    def register_user(self, email: str, username: str, password: str, full_name: str) -> tuple[bool, str, dict | None]:
        email_c = email.strip().lower()
        user_c = username.strip().lower()
        if not email_c or "@" not in email_c:
            return False, "Format email tidak valid.", None
        if len(user_c) < 3:
            return False, "Username minimal 3 karakter.", None
        if len(password) < 6:
            return False, "Password minimal 6 karakter.", None

        s, _ = self._get_session()
        try:
            dup = (
                s.execute(select(User).where((User.email == email_c) | (User.username == user_c)))
                .scalars()
                .first()
            )
            if dup:
                return False, "Email atau username sudah terdaftar.", None
            u = User(
                email=email_c,
                username=user_c,
                password_hash=hash_secret(password),
                full_name=full_name.strip() or user_c,
                role="user",  # Registrasi publik selalu role user (RBAC)
                is_active=True,
            )
            s.add(u)
            s.commit()
            s.refresh(u)
            return True, "Registrasi berhasil! Silakan login.", self._user_dict(u)
        finally:
            s.close()

    def authenticate(self, identifier: str, password: str) -> tuple[bool, str, dict | None]:
        ident = identifier.strip().lower()
        s, _ = self._get_session()
        try:
            u = (
                s.execute(select(User).where((User.email == ident) | (User.username == ident)))
                .scalars()
                .first()
            )
            if not u or not verify_secret(password, u.password_hash):
                return False, "Email/username atau password salah.", None
            if not u.is_active:
                return False, "Akun ini dinonaktifkan oleh administrator.", None
            return True, "Login berhasil.", self._user_dict(u)
        finally:
            s.close()

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        """Ambil data user berdasarkan id (dipakai validasi token JWT)."""
        s, _ = self._get_session()
        try:
            u = s.get(User, user_id)
            return self._user_dict(u) if u else None
        finally:
            s.close()

    def update_profile(self, user_id: str, full_name: str, daily_goal_min: int, new_password: str = "") -> tuple[bool, str]:
        s, _ = self._get_session()
        try:
            u = s.get(User, user_id)
            if not u:
                return False, "User tidak ditemukan."
            u.full_name = full_name.strip() or u.full_name
            u.daily_goal_min = max(10, min(600, int(daily_goal_min)))
            if new_password.strip():
                if len(new_password.strip()) < 6:
                    return False, "Password baru minimal 6 karakter."
                u.password_hash = hash_secret(new_password.strip())
            s.commit()
            return True, "Profil diperbarui."
        finally:
            s.close()

    # ====================== DEVICES (PAIRING & ISOLASI OWNER) ======================
    def list_user_devices(self, user_id: str) -> list[dict[str, Any]]:
        s, _ = self._get_session()
        try:
            devs = s.execute(select(Device).where(Device.user_id == user_id)).scalars().all()
            return [self._device_dict(d) for d in devs]
        finally:
            s.close()

    def get_device_owner_id(self, device_code: str) -> str | None:
        s, _ = self._get_session()
        try:
            d = s.execute(select(Device).where(Device.device_code == device_code)).scalars().first()
            return d.user_id if d else None
        finally:
            s.close()

    def claim_device(self, user_id: str, device_code: str, claim_secret: str, custom_name: str = "") -> tuple[bool, str]:
        code = device_code.strip()
        s, _ = self._get_session()
        try:
            d = s.execute(select(Device).where(Device.device_code == code)).scalars().first()
            if not d:
                return False, f"Perangkat `{code}` belum terdaftar oleh Admin."
            if d.user_id and d.user_id != user_id:
                return False, f"Perangkat `{code}` sudah ditautkan ke pengguna lain."
            if not verify_secret(claim_secret.strip(), d.claim_secret_hash):
                return False, "Kode pairing (claim secret) salah."
            d.user_id = user_id
            if custom_name.strip():
                d.name = custom_name.strip()
            s.commit()
            return True, f"Perangkat `{code}` berhasil ditautkan ke akunmu!"
        finally:
            s.close()

    def unclaim_device(self, user_id: str, device_code: str) -> tuple[bool, str]:
        s, _ = self._get_session()
        try:
            d = (
                s.execute(select(Device).where(Device.device_code == device_code, Device.user_id == user_id))
                .scalars()
                .first()
            )
            if not d:
                return False, "Perangkat tidak ditemukan di akun Anda."
            d.user_id = None
            s.commit()
            return True, f"Tautan perangkat `{device_code}` dilepas."
        finally:
            s.close()

    def update_device_heartbeat(self, device_code: str, state: str | None = None, is_demo: bool | None = None) -> None:
        s, _ = self._get_session()
        try:
            d = s.execute(select(Device).where(Device.device_code == device_code)).scalars().first()
            if d:
                if state:
                    d.last_state = state
                if is_demo is not None:
                    d.is_demo_mode = bool(is_demo)
                d.last_seen_at = utcnow()
                s.commit()
        finally:
            s.close()

    # ====================== SESSIONS, PREDICTIONS, LITERACY, CHAT ======================
    def _upsert_session_in_tx(self, s: Session, data: dict[str, Any]) -> FocusSession:
        existing = (
            s.execute(
                select(FocusSession).where(
                    FocusSession.device_code == data["device_code"],
                    FocusSession.external_session_id == data["external_session_id"],
                )
            )
            .scalars()
            .first()
        )
        if existing:
            for k in ("focus_s", "completion_ratio", "result", "end_reason", "away_count", "away_total_s", "dock_lift_count"):
                if k in data:
                    setattr(existing, k, data[k])
            return existing
        obj = FocusSession(**data)
        s.add(obj)
        return obj

    def save_focus_session(self, data: dict[str, Any]) -> str:
        dev_code = str(data.get("device_code") or data.get("device") or "fl-01")
        payload = {
            "user_id": data.get("user_id") or self.get_device_owner_id(dev_code),
            "device_code": dev_code,
            "external_session_id": str(data.get("external_session_id") or data.get("session_id") or uuid.uuid4()),
            "start_ts": int(data.get("start_ts") or int(datetime.now(timezone.utc).timestamp())),
            "end_ts": int(data.get("end_ts") or int(datetime.now(timezone.utc).timestamp())),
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
        }
        s, using_mysql = self._get_session()
        try:
            obj = self._upsert_session_in_tx(s, payload)
            s.commit()
            s.refresh(obj)
            if not using_mysql:
                self._enqueue_for_mysql_sync("session", payload)
            return obj.id
        finally:
            s.close()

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
        s, using_mysql = self._get_session()
        try:
            if session_id:
                fs = s.get(FocusSession, session_id)
                if fs and fs.user_id == user_id:
                    if end_tag:
                        fs.user_end_tag = end_tag
                    if end_note is not None:
                        fs.user_end_note = end_note.strip()
            if book_title.strip():
                lit_data = {
                    "focus_session_id": session_id,
                    "user_id": user_id,
                    "book_title": book_title.strip(),
                    "pages_read": max(0, int(pages_read)),
                    "summary_note": summary_note.strip() or None,
                }
                s.add(LiteracyLog(**lit_data))
                if not using_mysql:
                    self._enqueue_for_mysql_sync("literacy", lit_data)
            s.commit()
            return True, "Catatan refleksi & literasi tersimpan!"
        finally:
            s.close()

    def save_prediction(
        self,
        device_code: str,
        predicted_label: str,
        confidence_score: float,
        source: str,
        features: dict[str, Any],
        user_id: str | None = None,
    ) -> None:
        uid = user_id or self.get_device_owner_id(device_code)
        payload = {
            "user_id": uid,
            "device_code": device_code,
            "predicted_label": predicted_label,
            "confidence_score": float(confidence_score),
            "source": source,
            "distance_cm": float(features.get("distance_cm", 55.0)),
            "distance_std": float(features.get("distance_std", 0.0)),
            "distance_delta": float(features.get("distance_delta", 0.0)),
            "light_pct": int(features.get("light_pct", 50)),
            "dock": bool(features.get("dock", True)),
        }
        s, using_mysql = self._get_session()
        try:
            s.add(MLPrediction(**payload))
            s.commit()
            if not using_mysql:
                self._enqueue_for_mysql_sync("prediction", payload)
        finally:
            s.close()

    def save_chat_log(self, user_id: str, llm_provider: str, prompt: str, reply: str) -> None:
        payload = {
            "user_id": user_id,
            "llm_provider": llm_provider,
            "user_prompt": prompt,
            "assistant_reply": reply,
        }
        s, using_mysql = self._get_session()
        try:
            s.add(AIChatLog(**payload))
            s.commit()
            if not using_mysql:
                self._enqueue_for_mysql_sync("chat", payload)
        finally:
            s.close()

    def get_user_sessions_df(self, user_id: str) -> pd.DataFrame:
        s, _ = self._get_session()
        try:
            rows = (
                s.execute(
                    select(FocusSession)
                    .where(FocusSession.user_id == user_id)
                    .order_by(FocusSession.start_ts.asc())
                )
                .scalars()
                .all()
            )
            return pd.DataFrame(
                [
                    {
                        "id": r.id,
                        "device": r.device_code,
                        "session_id": r.external_session_id,
                        "start_ts": r.start_ts,
                        "end_ts": r.end_ts,
                        "target_s": r.target_s,
                        "focus_s": r.focus_s,
                        "completion_ratio": r.completion_ratio,
                        "result": r.result,
                        "end_reason": r.end_reason,
                        "user_end_tag": r.user_end_tag,
                        "user_end_note": r.user_end_note,
                        "away_count": r.away_count,
                        "away_total_s": r.away_total_s,
                        "first_away_min": r.first_away_min,
                        "dock_lift_count": r.dock_lift_count,
                        "avg_light_raw": r.avg_light_raw,
                        "baseline_cm": r.baseline_cm,
                        "demo": r.is_demo,
                    }
                    for r in rows
                ]
            )
        finally:
            s.close()

    def get_user_predictions_df(self, user_id: str, limit: int = 200) -> pd.DataFrame:
        s, _ = self._get_session()
        try:
            rows = (
                s.execute(
                    select(MLPrediction)
                    .where(MLPrediction.user_id == user_id)
                    .order_by(desc(MLPrediction.id))
                    .limit(limit)
                )
                .scalars()
                .all()
            )
            rows = list(reversed(rows))
            return pd.DataFrame(
                [
                    {
                        "timestamp_wib": r.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                        "device_code": r.device_code,
                        "distance_cm": r.distance_cm,
                        "distance_std": r.distance_std,
                        "distance_delta": r.distance_delta,
                        "light_pct": r.light_pct,
                        "dock": int(bool(r.dock)),
                        "label": r.predicted_label,
                        "confidence": r.confidence_score,
                        "source": r.source,
                    }
                    for r in rows
                ]
            )
        finally:
            s.close()

    def get_user_literacy_df(self, user_id: str) -> pd.DataFrame:
        s, _ = self._get_session()
        try:
            rows = (
                s.execute(
                    select(LiteracyLog)
                    .where(LiteracyLog.user_id == user_id)
                    .order_by(desc(LiteracyLog.created_at))
                )
                .scalars()
                .all()
            )
            return pd.DataFrame(
                [
                    {
                        "tanggal": r.created_at.strftime("%Y-%m-%d %H:%M"),
                        "book_title": r.book_title,
                        "pages_read": r.pages_read,
                        "summary_note": r.summary_note or "-",
                    }
                    for r in rows
                ]
            )
        finally:
            s.close()

    def get_user_chat_history(self, user_id: str, limit: int = 30) -> list[dict[str, str]]:
        s, _ = self._get_session()
        try:
            rows = (
                s.execute(
                    select(AIChatLog)
                    .where(AIChatLog.user_id == user_id)
                    .order_by(desc(AIChatLog.id))
                    .limit(limit)
                )
                .scalars()
                .all()
            )
            msgs: list[dict[str, str]] = []
            for r in reversed(rows):
                msgs.append({"role": "user", "content": r.user_prompt})
                msgs.append({"role": "assistant", "content": r.assistant_reply, "provider": r.llm_provider})
            return msgs
        finally:
            s.close()

    # ====================== ADMIN DASHBOARD & AUDIT LOG (RBAC) ======================
    def admin_overview(self) -> dict[str, Any]:
        s, _ = self._get_session()
        try:
            total_users = int(s.execute(select(func.count()).select_from(User)).scalar_one())
            active_users = int(s.execute(select(func.count()).select_from(User).where(User.is_active.is_(True))).scalar_one())
            total_devices = int(s.execute(select(func.count()).select_from(Device)).scalar_one())
            claimed_devices = int(s.execute(select(func.count()).select_from(Device).where(Device.user_id.is_not(None))).scalar_one())
            total_sessions = int(s.execute(select(func.count()).select_from(FocusSession)).scalar_one())
            completed_sessions = int(
                s.execute(select(func.count()).select_from(FocusSession).where(FocusSession.result == "SELESAI")).scalar_one()
            )
            total_preds = int(s.execute(select(func.count()).select_from(MLPrediction)).scalar_one())
            return {
                "total_users": total_users,
                "active_users": active_users,
                "total_devices": total_devices,
                "claimed_devices": claimed_devices,
                "total_sessions": total_sessions,
                "completion_rate_pct": round((completed_sessions / total_sessions * 100.0) if total_sessions else 0.0, 1),
                "total_predictions": total_preds,
                "db_backend": self.active_backend_label(),
                "pending_sqlite_sync": self.pending_sync_count(),
            }
        finally:
            s.close()

    def admin_list_users(self) -> list[dict[str, Any]]:
        s, _ = self._get_session()
        try:
            users = s.execute(select(User).order_by(desc(User.created_at))).scalars().all()
            return [self._user_dict(u) for u in users]
        finally:
            s.close()

    def admin_update_user(
        self, admin_id: str, target_user_id: str, is_active: bool | None = None, role: str | None = None
    ) -> tuple[bool, str]:
        if admin_id == target_user_id and (is_active is False or role == "user"):
            return False, "Admin tidak dapat menonaktifkan atau menurunkan role dirinya sendiri."
        s, _ = self._get_session()
        try:
            u = s.get(User, target_user_id)
            if not u:
                return False, "Pengguna tidak ditemukan."
            changes = []
            if is_active is not None:
                u.is_active = bool(is_active)
                changes.append(f"is_active={u.is_active}")
            if role in ("user", "admin"):
                u.role = role
                changes.append(f"role={u.role}")
            s.add(
                AdminAuditLog(
                    admin_user_id=admin_id,
                    action="UPDATE_USER",
                    target_type="user",
                    target_id=u.username,
                    details=", ".join(changes),
                )
            )
            s.commit()
            return True, f"Pengguna `{u.username}` berhasil diperbarui."
        finally:
            s.close()

    def admin_list_devices(self) -> list[dict[str, Any]]:
        s, _ = self._get_session()
        try:
            devs = s.execute(select(Device).order_by(desc(Device.created_at))).scalars().all()
            users_map = {u.id: u.username for u in s.execute(select(User)).scalars().all()}
            out = []
            for d in devs:
                item = self._device_dict(d)
                item["owner_username"] = users_map.get(d.user_id, "-") if d.user_id else "Belum diklaim"
                out.append(item)
            return out
        finally:
            s.close()

    def admin_register_device(self, admin_id: str, device_code: str, name: str = "") -> tuple[bool, str, str | None]:
        code = device_code.strip()
        if len(code) < 3:
            return False, "Kode perangkat minimal 3 karakter (contoh: fl-02).", None
        s, _ = self._get_session()
        try:
            if s.execute(select(Device).where(Device.device_code == code)).scalars().first():
                return False, f"Perangkat `{code}` sudah terdaftar.", None
            claim_secret = new_claim_secret(code)
            s.add(
                Device(
                    device_code=code,
                    claim_secret_hash=hash_secret(claim_secret),
                    name=name.strip() or f"FocusLamp ({code})",
                )
            )
            s.add(
                AdminAuditLog(
                    admin_user_id=admin_id,
                    action="REGISTER_DEVICE",
                    target_type="device",
                    target_id=code,
                    details=f"name={name.strip() or code}",
                )
            )
            s.commit()
            return True, f"Perangkat `{code}` berhasil didaftarkan!", claim_secret
        finally:
            s.close()

    def admin_rotate_secret(self, admin_id: str, device_code: str) -> tuple[bool, str, str | None]:
        """Buat kode pairing BARU (untuk dicetak sebagai QR). Kode lama langsung tidak berlaku."""
        s, _ = self._get_session()
        try:
            d = s.execute(select(Device).where(Device.device_code == device_code.strip())).scalars().first()
            if not d:
                return False, "Perangkat tidak ditemukan.", None
            secret = new_claim_secret(device_code)
            d.claim_secret_hash = hash_secret(secret)
            s.add(AdminAuditLog(admin_user_id=admin_id, action="ROTATE_PAIRING", target_type="device",
                                target_id=device_code, details="kode pairing & QR baru"))
            s.commit()
            return True, f"Kode pairing baru untuk `{device_code}` dibuat. Cetak QR-nya lalu tempel di bawah lampu.", secret
        finally:
            s.close()

    def admin_force_unclaim_device(self, admin_id: str, device_code: str) -> tuple[bool, str]:
        s, _ = self._get_session()
        try:
            d = s.execute(select(Device).where(Device.device_code == device_code)).scalars().first()
            if not d:
                return False, "Perangkat tidak ditemukan."
            old_owner = d.user_id or "none"
            d.user_id = None
            s.add(
                AdminAuditLog(
                    admin_user_id=admin_id,
                    action="FORCE_UNCLAIM_DEVICE",
                    target_type="device",
                    target_id=device_code,
                    details=f"previous_owner={old_owner}",
                )
            )
            s.commit()
            return True, f"Kepemilikan `{device_code}` berhasil dilepas paksa."
        finally:
            s.close()

    def admin_export_anonymized_sessions_df(self) -> pd.DataFrame:
        s, _ = self._get_session()
        try:
            rows = s.execute(select(FocusSession).order_by(FocusSession.start_ts.asc())).scalars().all()
            return pd.DataFrame(
                [
                    {
                        "user_hash": hashlib.sha256((r.user_id or "anon").encode()).hexdigest()[:12],
                        "device": r.device_code,
                        "session_id": r.external_session_id,
                        "start_ts": r.start_ts,
                        "end_ts": r.end_ts,
                        "target_s": r.target_s,
                        "focus_s": r.focus_s,
                        "completion_ratio": r.completion_ratio,
                        "result": r.result,
                        "end_reason": r.end_reason,
                        "away_count": r.away_count,
                        "away_total_s": r.away_total_s,
                        "dock_lift_count": r.dock_lift_count,
                        "avg_light_raw": r.avg_light_raw,
                        "demo": r.is_demo,
                    }
                    for r in rows
                ]
            )
        finally:
            s.close()

    def admin_audit_logs_df(self, limit: int = 100) -> pd.DataFrame:
        s, _ = self._get_session()
        try:
            rows = s.execute(select(AdminAuditLog).order_by(desc(AdminAuditLog.id)).limit(limit)).scalars().all()
            users_map = {u.id: u.username for u in s.execute(select(User)).scalars().all()}
            return pd.DataFrame(
                [
                    {
                        "waktu_utc": r.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                        "admin": users_map.get(r.admin_user_id, r.admin_user_id),
                        "aksi": r.action,
                        "target_tipe": r.target_type,
                        "target_id": r.target_id,
                        "detail": r.details or "-",
                    }
                    for r in rows
                ]
            )
        finally:
            s.close()

    @staticmethod
    def _user_dict(u: User) -> dict[str, Any]:
        return {
            "id": u.id,
            "email": u.email,
            "username": u.username,
            "full_name": u.full_name,
            "role": u.role,
            "is_active": bool(u.is_active),
            "daily_goal_min": int(u.daily_goal_min),
            "created_at": u.created_at.strftime("%Y-%m-%d %H:%M"),
        }

    @staticmethod
    def _device_dict(d: Device) -> dict[str, Any]:
        return {
            "id": d.id,
            "device_code": d.device_code,
            "user_id": d.user_id,
            "name": d.name,
            "last_state": d.last_state or "IDLE",
            "is_demo_mode": bool(d.is_demo_mode),
            "last_seen_at": d.last_seen_at.strftime("%Y-%m-%d %H:%M:%S") if d.last_seen_at else "-",
        }
