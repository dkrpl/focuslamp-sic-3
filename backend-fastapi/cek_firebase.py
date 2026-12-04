"""Cek apakah pengaturan Firebase di backend-fastapi/.env sudah benar.

Jalankan dari folder SIC-8.3:   python backend-fastapi\\cek_firebase.py
Tidak mengubah data apa pun selain satu catatan uji sementara (langsung dihapus lagi).
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(HERE / ".env")

import httpx  # noqa: E402

from app.config import load_settings  # noqa: E402
from app.services.firebase_store import FirebaseRtdbStore, load_service_account  # noqa: E402


def langkah(no: int, teks: str, ok: bool, saran: str = "") -> bool:
    print(f"[{'OK' if ok else 'GAGAL'}] {no}. {teks}")
    if not ok and saran:
        print(f"        -> {saran}")
    return ok


def main() -> int:
    s = load_settings(HERE / ".env")
    print("Cek pengaturan Firebase FocusLamp\n")
    semua = True
    semua &= langkah(1, f"DB_BACKEND = {s.db_backend}", s.db_backend == "firebase",
                     "Ubah DB_BACKEND=firebase di backend-fastapi/.env (sekarang masih memakai SQLite).")
    if not langkah(2, "FIREBASE_DATABASE_URL terisi", bool(s.firebase_database_url),
                   "Salin alamat Realtime Database dari Firebase Console (diakhiri .firebasedatabase.app)."):
        return 1
    try:
        akun = load_service_account()
    except Exception as exc:
        langkah(3, "Kunci akun layanan terbaca", False, str(exc))
        return 1
    if not langkah(3, "Kunci akun layanan terbaca", akun is not None,
                   "Simpan file .json dari Project settings -> Service accounts sebagai backend-fastapi/firebase-key.json"):
        return 1
    print(f"        project: {akun.get('project_id')}  ·  akun: {akun.get('client_email', '')[:40]}…")

    try:
        store = FirebaseRtdbStore(s.firebase_database_url, akun, app_name="cek-firebase")
        t0 = time.time()
        isi = store.get("/") or {}
        ms = (time.time() - t0) * 1000
        langkah(4, f"Terhubung ke Realtime Database ({ms:.0f} ms)", True)
        print(f"        isi saat ini: {', '.join(sorted(isi)) or '(masih kosong — wajar untuk project baru)'}")
        store.set("_cek_koneksi", {"waktu": int(time.time())})
        tulis_ok = (store.get("_cek_koneksi") or {}).get("waktu") is not None
        store.set("_cek_koneksi", None)
        semua &= langkah(5, "Bisa menulis & menghapus data uji", tulis_ok)
    except Exception as exc:
        langkah(4, "Terhubung ke Realtime Database", False,
                f"{exc}\n           Pastikan alamat database benar & file kunci berasal dari project yang sama.")
        return 1

    if not s.firebase_web_api_key:
        langkah(6, "FIREBASE_WEB_API_KEY terisi", False, "Salin Web API Key dari Project settings -> General.")
        return 1
    emu = os.environ.get("FIREBASE_AUTH_EMULATOR_HOST", "").strip()
    base = f"http://{emu}/identitytoolkit.googleapis.com" if emu else "https://identitytoolkit.googleapis.com"
    try:
        r = httpx.post(f"{base}/v1/accounts:signInWithPassword", params={"key": s.firebase_web_api_key},
                       json={"email": "cek-koneksi@focuslamp.invalid", "password": "bukan-password", "returnSecureToken": True},
                       timeout=10)
    except httpx.HTTPError as exc:
        langkah(6, "Menghubungi Firebase Authentication", False, f"Koneksi gagal ({exc}). Cek internet lalu ulangi.")
        return 1
    pesan = r.text
    if "API key not valid" in pesan or "API_KEY_INVALID" in pesan:
        langkah(6, "Web API Key valid", False, "Web API Key salah. Salin ulang dari Project settings -> General.")
        return 1
    if "CONFIGURATION_NOT_FOUND" in pesan or "OPERATION_NOT_ALLOWED" in pesan or "PASSWORD_LOGIN_DISABLED" in pesan:
        langkah(6, "Login Email/Password aktif di Firebase Authentication", False,
                "Firebase Console -> Build -> Authentication -> Get started -> Sign-in method -> aktifkan Email/Password.")
        return 1
    semua &= langkah(6, "Web API Key valid & login Email/Password aktif", True)

    print("\nSEMUA BERES. Jalankan dashboard: web-streamlit\\run_dashboard.bat" if semua else
          "\nAda yang perlu dibereskan (lihat tanda GAGAL di atas).")
    return 0 if semua else 1


if __name__ == "__main__":
    raise SystemExit(main())
