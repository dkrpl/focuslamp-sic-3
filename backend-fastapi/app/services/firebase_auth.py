"""Akun pengguna lewat Firebase Authentication.

Satu akun berlaku di web (Streamlit) dan Android: password disimpan & diperiksa oleh Firebase,
bukan oleh server FocusLamp. Server hanya menyimpan profil (nama, role, target harian) di RTDB.

- FirebaseAuthProvider : Firebase sungguhan (firebase-admin + REST signInWithPassword).
- MemoryAuthProvider   : tiruan di memori untuk pengujian.
"""
from __future__ import annotations

import os
import uuid
from typing import Any

import httpx

from .db_service import hash_secret, verify_secret


class AuthError(Exception):
    """Pesan sudah ramah pengguna (bahasa Indonesia)."""


_SIGNIN_ERRORS = {
    "EMAIL_NOT_FOUND": "Email/username atau password salah.",
    "INVALID_PASSWORD": "Email/username atau password salah.",
    "INVALID_LOGIN_CREDENTIALS": "Email/username atau password salah.",
    "USER_DISABLED": "Akun ini dinonaktifkan oleh administrator.",
    "TOO_MANY_ATTEMPTS_TRY_LATER": "Terlalu banyak percobaan masuk. Tunggu beberapa menit lalu coba lagi.",
}


class FirebaseAuthProvider:
    def __init__(self, app: Any, web_api_key: str):
        self.app = app
        self.web_api_key = web_api_key
        emu = os.environ.get("FIREBASE_AUTH_EMULATOR_HOST", "").strip()
        base = f"http://{emu}/identitytoolkit.googleapis.com" if emu else "https://identitytoolkit.googleapis.com"
        self.signin_url = f"{base}/v1/accounts:signInWithPassword"

    def create_user(self, email: str, password: str, display_name: str) -> str:
        from firebase_admin import auth

        try:
            rec = auth.create_user(email=email, password=password, display_name=display_name or None, app=self.app)
            return rec.uid
        except auth.EmailAlreadyExistsError:
            raise AuthError("Email atau username sudah terdaftar.")
        except ValueError as exc:
            raise AuthError(f"Data akun tidak valid: {exc}")

    def find_uid_by_email(self, email: str) -> str | None:
        from firebase_admin import auth

        try:
            return auth.get_user_by_email(email, app=self.app).uid
        except auth.UserNotFoundError:
            return None

    def sign_in(self, email: str, password: str) -> str:
        """Kembalikan uid bila email & password benar."""
        if not self.web_api_key:
            raise AuthError("FIREBASE_WEB_API_KEY belum diisi di pengaturan server.")
        try:
            r = httpx.post(self.signin_url, params={"key": self.web_api_key},
                           json={"email": email, "password": password, "returnSecureToken": True}, timeout=10)
        except httpx.HTTPError:
            raise AuthError("Tidak bisa menghubungi Firebase. Periksa koneksi internet server.")
        if r.status_code == 200:
            return r.json()["localId"]
        try:
            code = r.json()["error"]["message"].split(" ")[0].split(":")[0]
        except Exception:
            code = ""
        raise AuthError(_SIGNIN_ERRORS.get(code, "Email/username atau password salah."))

    def update_password(self, uid: str, password: str) -> None:
        from firebase_admin import auth

        auth.update_user(uid, password=password, app=self.app)

    def set_disabled(self, uid: str, disabled: bool) -> None:
        from firebase_admin import auth

        auth.update_user(uid, disabled=disabled, app=self.app)

    def update_display_name(self, uid: str, name: str) -> None:
        from firebase_admin import auth

        try:
            auth.update_user(uid, display_name=name or None, app=self.app)
        except Exception:
            pass  # nama tampilan hanya pelengkap


class MemoryAuthProvider:
    def __init__(self) -> None:
        self.users: dict[str, dict[str, Any]] = {}

    def create_user(self, email: str, password: str, display_name: str) -> str:
        if any(u["email"] == email for u in self.users.values()):
            raise AuthError("Email atau username sudah terdaftar.")
        uid = uuid.uuid4().hex[:28]
        self.users[uid] = {"email": email, "hash": hash_secret(password), "disabled": False, "name": display_name}
        return uid

    def find_uid_by_email(self, email: str) -> str | None:
        return next((uid for uid, u in self.users.items() if u["email"] == email), None)

    def sign_in(self, email: str, password: str) -> str:
        uid = self.find_uid_by_email(email)
        if not uid or not verify_secret(password, self.users[uid]["hash"]):
            raise AuthError(_SIGNIN_ERRORS["INVALID_LOGIN_CREDENTIALS"])
        if self.users[uid]["disabled"]:
            raise AuthError(_SIGNIN_ERRORS["USER_DISABLED"])
        return uid

    def update_password(self, uid: str, password: str) -> None:
        self.users[uid]["hash"] = hash_secret(password)

    def set_disabled(self, uid: str, disabled: bool) -> None:
        self.users[uid]["disabled"] = disabled

    def update_display_name(self, uid: str, name: str) -> None:
        self.users[uid]["name"] = name
