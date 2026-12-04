"""Perangkat & Profil (admin): semua lampu beserta pemakainya, mode demo, dan profil admin."""
from __future__ import annotations

import streamlit as st

import ui
from common import STATE_LABEL, api, call, devices, user


def _device_card(d: dict) -> str:
    return (f'<div class="fl-card" style="display:flex;gap:16px;align-items:center;flex-wrap:wrap">'
            f'<div style="width:58px;height:58px;border-radius:50%;background:#0F3F38;display:flex;align-items:center;justify-content:center;'
            f'box-shadow:0 0 22px rgba(94,234,212,0.45);flex:none"><div style="width:36px;height:36px;border-radius:50%;border:6px solid #5EEAD4;'
            f'box-sizing:border-box"></div></div><div style="display:flex;flex-direction:column;gap:2px;min-width:0">'
            f'<b style="font-size:16px">{ui.esc(d["name"])}</b><span style="font-size:13px;color:#4B5563">Kode <b>{ui.esc(d["device_code"])}</b> · '
            f'dipakai <b>{ui.esc(d.get("owner_username") or "belum ada")}</b> · '
            f'terakhir aktif {ui.esc(d["last_seen_at"])}</span><span style="font-size:12px;font-weight:700;color:#0F766E">'
            f'Status: {ui.esc(STATE_LABEL.get(d["last_state"], d["last_state"]))}{" · mode demo" if d["is_demo_mode"] else ""}</span></div></div>')


def _send_mode(code: str) -> None:
    if call(api().session_cmd, code, "set_mode", demo=bool(st.session_state[f"demo_{code}"])):
        st.toast("Perintah mode dikirim. Status berubah setelah lampu membalas.")


def render() -> None:
    ui.page_header("Perangkat & Profil", "Semua lampu FocusLamp, siapa yang memakainya, dan profil admin.")
    client = api()
    left, right = st.columns([1.3, 1], gap="large")

    with left:
        ui.section("Semua lampu", "bulb")
        devs = devices(refresh=True)
        if not devs:
            st.caption("Belum ada lampu terdaftar. Daftarkan di Panel Admin, tab Perangkat.")
        for d in devs:
            code = d["device_code"]
            st.markdown(_device_card(d), unsafe_allow_html=True)
            st.toggle("Mode demo", value=d["is_demo_mode"], key=f"demo_{code}",
                      help="Waktu sesi dipercepat untuk pengujian/demo. Sesi demo tidak dihitung di statistik.",
                      on_change=_send_mode, args=(code,))
            st.write("")
        st.markdown('<div class="fl-note">Pengguna menautkan lampu sendiri dengan <b>scan QR</b> di bawah lampu dari aplikasi '
                    'Android, lalu menaruh HP di dock dalam 2 menit. Buat atau cetak ulang QR di <b>Panel Admin → Perangkat</b>.</div>',
                    unsafe_allow_html=True)

    with right:
        u = user()
        ui.section("Profil", "user")
        st.markdown(f'<div class="fl-card" style="display:flex;gap:12px;align-items:center"><div style="width:50px;height:50px;border-radius:50%;'
                    f'background:#0F766E;color:#FFFFFF;display:flex;align-items:center;justify-content:center;font-weight:800">'
                    f'{ui.esc("".join(w[0] for w in u.get("full_name", "?").split()[:2]).upper())}</div><div><b>{ui.esc(u.get("full_name"))}</b><br>'
                    f'<span style="font-size:13px;color:#4B5563">{ui.esc(u.get("username"))} · {ui.esc(u.get("email"))}</span></div></div>',
                    unsafe_allow_html=True)
        with st.form("form_profil"):
            full_name = st.text_input("Nama lengkap", value=u.get("full_name", ""))
            goal = st.number_input("Target belajar harian (menit)", 10, 600, int(u.get("daily_goal_min", 60)), step=10)
            new_pwd = st.text_input("Password baru (kosongkan bila tidak diganti)", type="password")
            if st.form_submit_button("Simpan profil", type="primary", width="stretch"):
                res = call(client.update_me, full_name, int(goal), new_pwd)
                if res:
                    st.session_state["user"] = res
                    st.success("Profil tersimpan.")

        st.markdown(
            f'<div style="background:linear-gradient(160deg,#1F6F62,#0F3F38);color:#FFFFFF;border-radius:22px;padding:20px 22px;margin-top:12px">'
            f'<div style="display:flex;align-items:center;gap:8px;font-size:12px;font-weight:800;color:#5EEAD4;letter-spacing:0.06em">'
            f'{ui.icon("phone", 16)}APLIKASI ANDROID</div>'
            f'<p style="margin:8px 0 0;font-size:14px;color:#E6FFF7;line-height:1.55">Pengguna mendaftar dan memakai FocusLamp lewat '
            f'aplikasi Android. Aplikasi tersambung lewat Firebase, jadi dashboard ini cukup tetap menyala (laptop atau '
            f'Streamlit Cloud) sebagai server.</p></div>', unsafe_allow_html=True)
