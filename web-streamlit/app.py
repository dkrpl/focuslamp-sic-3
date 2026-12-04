"""Dashboard FocusLamp (Streamlit).

Jalankan:  streamlit run app.py
Bawaan (API_MODE=local): database, model ML, jembatan MQTT, dan AI berjalan di dalam Streamlit.
API_MODE=remote: memakai server FastAPI terpisah (backend-fastapi) di API_BASE_URL.
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / ".env")

import local_backend  # noqa: E402

local_backend.setup()  # mode local: layanan berjalan di dalam Streamlit; mode remote: memakai server FastAPI

import common  # noqa: E402
import ui  # noqa: E402
from common import STATE_LABEL, api, call, devices, health, logout, user  # noqa: E402
from views import admin, beranda, chat, dataset, live, login, model_eval, perangkat, riwayat  # noqa: E402

st.set_page_config(
    page_title="FocusLamp",
    page_icon=str(HERE / "assets" / "icon.svg"),
    layout="wide",
    initial_sidebar_state="expanded" if st.session_state.get("token") else "collapsed",
)
ui.apply_theme()

if not st.session_state.get("token"):
    st.navigation([st.Page(login.render, title="Masuk", default=True)], position="hidden").run()
    st.stop()

# Segarkan data akun sekali per sesi browser (juga memastikan token masih berlaku)
if not st.session_state.get("user_checked"):
    me = call(api().me, default=None)
    if me is None:
        logout()
        st.rerun()
    st.session_state["user"] = me
    st.session_state["user_checked"] = True

# Dashboard web khusus admin (pengguna biasa memakai aplikasi Android)
if (user().get("role") or "") != "admin":
    ui.page_header("Dashboard khusus admin", "Akun ini akun pengguna.")
    st.info("Sesi fokus, riwayat, dan Tanya AI ada di **aplikasi Android FocusLamp**. Masuk di aplikasi dengan email akun ini.",
            icon=":material/smartphone:")
    if st.button("Keluar", icon=":material/logout:"):
        logout()
        st.rerun()
    st.stop()

u = user()
common.PAGES.update({
    "beranda": st.Page(beranda.render, title="Beranda", icon=":material/home:", url_path="beranda", default=True),
    "live": st.Page(live.render, title="Live Monitoring", icon=":material/monitor_heart:", url_path="live"),
    "riwayat": st.Page(riwayat.render, title="Riwayat & Progres", icon=":material/bar_chart:", url_path="riwayat"),
    "model": st.Page(model_eval.render, title="Evaluasi Model", icon=":material/model_training:", url_path="model"),
    "perangkat": st.Page(perangkat.render, title="Perangkat & Profil", icon=":material/memory:", url_path="perangkat"),
})
sections = {"Ruang kerja": [common.PAGES[k] for k in ("beranda", "live", "riwayat", "model", "perangkat")]}
if u.get("role") == "admin":
    common.PAGES["dataset"] = st.Page(dataset.render, title="Rekam Dataset", icon=":material/fiber_manual_record:", url_path="dataset")
    common.PAGES["admin"] = st.Page(admin.render, title="Panel Admin", icon=":material/admin_panel_settings:", url_path="admin")
    sections["Admin"] = [common.PAGES["dataset"], common.PAGES["admin"]]

st.logo(str(HERE / "assets" / "logo_dark.svg"), size="large", icon_image=str(HERE / "assets" / "icon.svg"))
nav = st.navigation(sections)

# ---------- Sidebar: kartu pengguna + status sistem ----------
with st.sidebar:
    initials = "".join(w[0] for w in (u.get("full_name") or "?").split()[:2]).upper()
    codes = ", ".join(d["device_code"] for d in devices()) or "belum ada lampu"
    h = health(api().base_url)
    rows = ""
    if h:
        dot = lambda ok: "#10B981" if ok else "#F59E0B"  # noqa: E731
        db_label = str(h.get("database", ""))
        db_ok = db_label.startswith("Firebase") and "menunggu" not in db_label
        items = [
            (db_ok, "Database: Firebase" if db_label.startswith("Firebase") else "Database: SQLite lokal"),
            *([("aktif" in h.get("bridge", ""), "Jembatan Android aktif" if "aktif" in h.get("bridge", "")
                else "Jembatan Android: cadangan")] if db_label.startswith("Firebase") else []),
            (h["mqtt"]["connected"], "MQTT tersambung" if h["mqtt"]["connected"] else "MQTT belum tersambung"),
            (h["ml"]["ready"], f'Model {h["ml"]["model_name"] or "-"} siap' if h["ml"]["ready"] else "Model ML belum ada"),
            (True, f'AI: {h["llm"].split(" · ")[0]}'),
        ]
        rows = "".join(f'<div style="display:flex;gap:8px;align-items:center"><span class="fl-dot" style="background:{dot(ok)};flex:none"></span>'
                       f'{ui.esc(t)}</div>' for ok, t in items)
    else:
        rows = '<div>Server FocusLamp tidak bisa dihubungi.</div>'
    st.markdown(
        f'<div class="fl-side-status"><b style="font-size:11px;letter-spacing:0.08em;color:#6B7280">STATUS SISTEM</b>{rows}</div>'
        f'<div class="fl-side-user"><div class="av">{ui.esc(initials)}</div><div style="min-width:0;line-height:1.3">'
        f'<b style="color:#0F172A">{ui.esc(u.get("full_name"))}</b><br><span style="font-size:12px;color:#4B5563">'
        f'{ui.esc(u.get("role", "").title())} · {ui.esc(codes)}</span></div></div>',
        unsafe_allow_html=True,
    )
    st.write("")
    if st.button("Keluar", icon=":material/logout:", width="stretch"):
        logout()
        st.rerun()

# ---------- Bar atas: nama halaman, status lampu, tombol cepat ----------
with st.container(horizontal=True, vertical_alignment="center", key="fl_topbar"):
    st.markdown(f'<span class="fl-top-title">{ui.esc(nav.title)}</span>', unsafe_allow_html=True, width="stretch")
    dev = next((d for d in devices() if d["device_code"] == common.selected_device()), None)
    if dev:
        st.markdown(f'<span class="fl-chip" style="background:#F1F5F4;color:#374151">{ui.esc(dev["device_code"])} · '
                    f'{ui.esc(STATE_LABEL.get(dev["last_state"], dev["last_state"]))}</span>', unsafe_allow_html=True, width="content")
    if nav.url_path not in ("live",):
        if st.button("Mulai Sesi", icon=":material/play_arrow:", key="top_start"):
            st.switch_page(common.PAGES["live"])

# Skrip kecil: angka di kartu menghitung naik saat pertama muncul
st.html(ui.COUNTER_JS, unsafe_allow_javascript=True)
chat.floating()
nav.run()
