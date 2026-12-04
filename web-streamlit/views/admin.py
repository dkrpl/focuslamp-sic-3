"""Panel Admin: ringkasan sistem, pengguna, perangkat + QR lampu, audit log, ekspor anonim."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import ui
from common import api, call, user


def render() -> None:
    ui.page_header("Panel Admin", "Hanya terlihat oleh akun admin.")
    client = api()
    ov = call(client.admin_overview, default=None)
    if not ov:
        return
    ui.kpi_row([
        ui.kpi("Pengguna", f'{ov["active_users"]} aktif', f'dari {ov["total_users"]} akun'),
        ui.kpi("Lampu", f'{ov["claimed_devices"]} tertaut', f'dari {ov["total_devices"]} terdaftar'),
        ui.kpi("Sesi", str(ov["total_sessions"]), f'{ov["completion_rate_pct"]:.0f}% tuntas'),
        ui.kpi("Prediksi ML", f'{ov["total_predictions"]:,}'.replace(",", "."), "tersimpan"),
    ])
    st.caption(f'Database: {ov["db_backend"]} · antrean sync: {ov["pending_sqlite_sync"]} · MQTT: '
               f'{"tersambung" if ov["mqtt_connected"] else "belum tersambung"} · LLM: {ov["llm"]}')

    t1, t2, t3, t4 = st.tabs(["Pengguna", "Perangkat", "Audit log", "Sistem"])
    with t1:
        users = call(client.admin_users, default=[]) or []
        if users:
            st.dataframe(pd.DataFrame(users)[["username", "full_name", "email", "role", "is_active", "daily_goal_min", "created_at"]],
                         hide_index=True)
            others = {u["id"]: f'{u["username"]} ({u["role"]}, {"aktif" if u["is_active"] else "nonaktif"})' for u in users
                      if u["id"] != user().get("id")}
            if others:
                with st.form("form_user"):
                    uid = st.selectbox("Pilih pengguna", list(others), format_func=others.get)
                    c1, c2 = st.columns(2)
                    active = c1.selectbox("Status", ["aktif", "nonaktif"])
                    role = c2.selectbox("Role", ["user", "admin"])
                    if st.form_submit_button("Simpan perubahan", type="primary"):
                        res = call(client.admin_update_user, uid, is_active=active == "aktif", role=role)
                        if res:
                            st.success(res["message"])
    with t2:
        st.caption("Pengguna menautkan lampu dengan **scan QR** di bawah lampu dari aplikasi Android. "
                   "Daftarkan lampu baru atau buat QR baru di sini, lalu cetak dan tempel stikernya.")
        with st.form("form_dev", clear_on_submit=True):
            c1, c2 = st.columns(2)
            code = c1.text_input("Kode perangkat baru", placeholder="fl-02")
            name = c2.text_input("Nama", placeholder="Lampu Lab")
            if st.form_submit_button("Daftarkan lampu + buat QR", type="primary", icon=":material/qr_code_2:"):
                res = call(client.admin_register_device, code, name)
                if res:
                    st.session_state["_qr_new"] = (res["device_code"], res["claim_secret"], name)
        if st.session_state.get("_qr_new"):
            dc, sec, nm = st.session_state["_qr_new"]
            st.success(f"Lampu `{dc}` terdaftar.")
            ui.show_qr(dc, sec, nm, key="qr_new")
        devs = call(client.admin_devices, default=[]) or []
        if devs:
            with st.expander("Buat QR baru untuk lampu yang sudah ada", icon=":material/qr_code_2:"):
                st.caption("Dipakai bila stiker hilang/rusak, atau untuk mengganti kode bawaan. QR lama langsung tidak berlaku.")
                names = {d["device_code"]: d.get("name") or d["device_code"] for d in devs}
                q1, q2 = st.columns([2, 1], vertical_alignment="bottom")
                pick_qr = q1.selectbox("Lampu", list(names), format_func=lambda c: f"{names[c]} ({c})", key="qr_pick")
                if q2.button("Buat QR baru", width="stretch", key="qr_rotate"):
                    res = call(client.admin_new_pairing, pick_qr)
                    if res:
                        st.session_state["_qr_rot"] = (pick_qr, res["claim_secret"], names[pick_qr])
                if st.session_state.get("_qr_rot"):
                    dc, sec, nm = st.session_state["_qr_rot"]
                    ui.show_qr(dc, sec, nm, key="qr_rot")
        if devs:
            st.dataframe(pd.DataFrame(devs)[["device_code", "name", "owner_username", "last_state", "is_demo_mode", "last_seen_at"]],
                         hide_index=True)
            claimed = [d["device_code"] for d in devs if d.get("user_id")]
            if claimed:
                c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
                pick = c1.selectbox("Lepas paksa kepemilikan", claimed)
                if c2.button("Lepas paksa", width="stretch"):
                    res = call(client.admin_unclaim, pick)
                    if res:
                        st.success(res["message"])
    with t3:
        logs = call(client.admin_audit, default=[]) or []
        if logs:
            st.dataframe(pd.DataFrame(logs), hide_index=True)
        else:
            st.caption("Belum ada aktivitas admin.")
    with t4:
        c1, c2, c3 = st.columns(3)
        csv = call(client.admin_export_csv, default=b"", quiet=True)
        c1.download_button("Ekspor sesi (anonim) CSV", csv or b"", "focuslamp_sesi_anonim.csv", "text/csv", width="stretch")
        if c2.button("Muat ulang model ML", width="stretch"):
            res = call(client.admin_reload_model)
            if res:
                (st.success if res["ok"] else st.error)(res["message"])
        if c3.button("Sinkronkan data tertunda", width="stretch"):
            res = call(client.admin_sync)
            if res:
                st.info(res["message"])
