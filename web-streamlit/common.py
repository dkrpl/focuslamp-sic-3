"""Status sesi login + pembungkus panggilan API yang ramah error."""
from __future__ import annotations

import socket
from typing import Any, Callable

import streamlit as st

from api_client import ApiError, FocusApi

# Diisi oleh app.py: objek halaman st.Page untuk st.switch_page / st.page_link
PAGES: dict = {}


def api() -> FocusApi:
    return FocusApi(token=st.session_state.get("token"))


def user() -> dict:
    return st.session_state.get("user") or {}


def logout() -> None:
    for k in list(st.session_state.keys()):
        del st.session_state[k]


def call(fn: Callable, *args, default: Any = None, quiet: bool = False, **kwargs) -> Any:
    """Panggil API; tampilkan pesan yang mudah dipahami bila gagal. Token kedaluwarsa -> keluar."""
    try:
        return fn(*args, **kwargs)
    except ApiError as e:
        if e.status == 401 and st.session_state.get("token"):
            logout()
            st.warning("Sesi login berakhir. Silakan masuk lagi.")
            st.rerun()
        if not quiet:
            st.error(e.message)
        return default


@st.cache_data(ttl=10, show_spinner=False)
def health(base_url: str) -> dict | None:
    try:
        return FocusApi(base_url=base_url).health()
    except ApiError:
        return None


def is_admin() -> bool:
    return user().get("role") == "admin"


def devices(refresh: bool = False) -> list[dict]:
    """Admin memantau SEMUA lampu; akun biasa hanya lampunya sendiri."""
    if refresh or "devices" not in st.session_state:
        fn = api().admin_devices if is_admin() else api().devices
        st.session_state["devices"] = call(fn, default=[], quiet=True) or []
    return st.session_state["devices"]


def selected_device() -> str | None:
    devs = devices()
    codes = [d["device_code"] for d in devs]
    if not codes:
        return None
    if st.session_state.get("device_code") not in codes:
        st.session_state["device_code"] = codes[0]
    return st.session_state["device_code"]


def lan_ip() -> str:
    """IP laptop di WiFi (untuk diisi di aplikasi Android). Tidak mengirim data ke mana pun."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "IP-LAPTOP"
    finally:
        s.close()


STATE_LABEL = {
    "FOCUS": "SESI BERJALAN", "AWAY": "TIMER DIJEDA", "READY": "SIAP · HP DI DOCK", "IDLE": "MENUNGGU HP",
    "SELESAI": "SESI TUNTAS", "END_PAKSA": "SESI DIHENTIKAN", "DITINGGAL": "SESI DITINGGAL",
}
EVENT_LABEL = {
    "SESSION_START": "Sesi dimulai", "AWAY_START": "Pergi dari meja", "AWAY_END": "Kembali ke meja",
    "TIMER_PAUSE": "Timer dijeda", "DOCK_LIFTED": "HP diangkat dari dock", "DOCK_RETURNED": "HP kembali ke dock",
    "SESSION_END": "Sesi selesai", "START_REJECTED": "Mulai ditolak (HP belum di dock)", "ML_PREDICTION": "Prediksi model",
}
RESULT_LABEL = {"SELESAI": "Tuntas", "END_PAKSA": "Dihentikan", "DITINGGAL": "Ditinggal"}
REASON_LABEL = {"waktu_habis": "Waktu habis", "tombol_end": "Tombol END", "hp_diangkat": "HP diangkat",
                "ditinggal": "Ditinggal", "dashboard": "Stop dari dashboard"}
