"""Rekam Dataset (khusus admin): rekam data sensor asli dengan tombol, tanpa terminal dan tanpa kabel USB.

Lampu mengirim data sensor lewat MQTT. Saat tombol "Mulai rekam" ditekan, server menangkap data itu dan
menyimpannya ke ml/data/dataset_focuslamp_stage3.csv dengan format yang sama seperti ml/collect_dataset.py.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import ui
from common import api, call

GUIDE = {
    "OPTIMAL_FOCUS": ("Duduk tenang menghadap lampu, HP di dock, lampu kamar menyala.",
                      "Ganti orang, jarak duduk sedikit maju/mundur, siang atau malam."),
    "LOW_LIGHT_RISK": ("Duduk tenang, HP di dock, tapi lampu kamar dimatikan / tirai ditutup.",
                       "Coba gelap total dan remang-remang. Jangan arahkan senter ke sensor cahaya."),
    "DISTRACTED": ("Gelisah: maju-mundur, menoleh, bersandar, atau HP diangkat dari dock.",
                   "Separuh rekaman bergerak-gerak, separuh rekaman sambil main HP."),
    "AWAY": ("Tidak ada orang di depan lampu.",
             "Kursi kosong atau didorong masuk, HP ada atau tidak di dock."),
}
REFRESH_SEC = 1.5


def _class_card(c: dict, min_takes: int) -> str:
    m = ui.CLASS_META[c["label"]]
    done = c["takes"] >= min_takes
    pct = min(100.0, c["takes"] / 5 * 100)
    if done:
        badge = f'<span class="fl-ok">{ui.icon("check", 14, stroke=2.6)}{"cukup" if c["takes"] >= 5 else "minimal terpenuhi · saran 5"}</span>'
    else:
        badge = f"kurang {min_takes - c['takes']} rekaman"
    return (
        f'<div class="fl-kpi"><span class="fl-chip" style="background:{m["bg"]};color:{m["fg"]}">{ui.esc(m["title"])}</span>'
        f'<div class="val" style="margin-top:8px">{c["takes"]} <span style="font-size:15px;font-weight:600;color:#4B5563">rekaman</span></div>'
        f'<div class="hint">{c["rows"]} baris · <b style="color:{"#1E7A4C" if done else "#8A5A00"}">{badge}</b></div>'
        f'<div class="fl-bar" style="margin-top:8px"><div style="width:{pct:.0f}%;background:{m["bar"]}"></div></div></div>'
    )


def _summary(summary: dict) -> None:
    mt = summary["min_takes_per_class"]
    cards = summary["classes"]
    st.markdown(ui.kpi_grid("".join(_class_card(c, mt) for c in cards), len(cards)), unsafe_allow_html=True)
    total, need = summary["total_rows"], summary["min_rows"]
    if summary["ready_for_training"]:
        st.markdown(f'<div class="fl-note" style="margin-top:10px">Dataset siap dilatih: {total} baris. Unduh file CSV di bagian '
                    f'<b>Kelola data</b> di bawah, lalu unggah ke Google Colab bersama <code>train_stage3.py</code>. '
                    f'Tambahan rekaman dengan variasi baru tetap membantu model.</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="fl-warn" style="margin-top:10px">Target: setiap kondisi minimal {mt} rekaman (saran 5) dan total '
                    f'minimal {need} baris. Sekarang {total} baris.</div>', unsafe_allow_html=True)


@st.fragment(run_every=REFRESH_SEC)
def _recorder(code: str) -> None:
    client = api()
    s = call(client.recorder_status, code, default=None, quiet=True)
    if s is None:
        st.markdown('<div class="fl-warn">Status perekam tidak bisa dibaca. Muat ulang halaman.</div>', unsafe_allow_html=True)
        return
    job = s.get("job") or {}
    recording = job.get("status") == "recording"

    # Take baru tersimpan / dibatalkan -> segarkan seluruh halaman (ringkasan & daftar rekaman)
    marker = (job.get("status"), job.get("take_id"))
    if job.get("status") in ("saved", "cancelled", "error") and st.session_state.get("_ds_marker") != marker:
        st.session_state["_ds_marker"] = marker
        if st.session_state.pop("_ds_waiting", False):
            st.rerun()
    if recording:
        st.session_state["_ds_waiting"] = True

    # ---------- 1. Koneksi lampu ----------
    seen = s.get("last_seen_sec")
    online = s.get("mqtt_connected") and seen is not None and seen <= 15
    interval = s.get("interval_sec") or 3.0
    if not s.get("mqtt_connected"):
        st.markdown('<div class="fl-warn">Dashboard belum tersambung ke MQTT (EMQX). Cek isian MQTT di <code>backend-fastapi/.env</code>, '
                    'lalu jalankan ulang dashboard.</div>', unsafe_allow_html=True)
    elif seen is None:
        st.markdown(f'<div class="fl-warn">Menunggu data dari lampu <b>{ui.esc(code)}</b>… Pastikan lampu menyala dan LED kuning menyala '
                    'terus (tanda sudah tersambung internet).</div>', unsafe_allow_html=True)
    elif not online:
        st.markdown(f'<div class="fl-warn">Data terakhir dari lampu {seen:.0f} detik lalu. Lampu mungkin mati atau WiFi-nya putus.</div>',
                    unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="fl-note">Lampu <b>{ui.esc(code)}</b> tersambung · data sensor masuk tiap ±{interval:.0f} detik.</div>',
                    unsafe_allow_html=True)
    if s.get("last_sample"):
        st.markdown(ui.sensor_tiles(s["last_sample"]), unsafe_allow_html=True)

    left, right = st.columns([2, 3])
    # ---------- 2. Kalibrasi ----------
    with left, st.container(key="fl_ds_calib"):
        st.markdown(ui.card_title("Kalibrasi posisi duduk", "ruler"), unsafe_allow_html=True)
        cal, base = s.get("calibrating"), s.get("baseline_cm")
        if cal:
            st.progress(cal["got"] / cal["need"], text=f"Mengukur jarak… {cal['got']}/{cal['need']}. Tetap duduk tegak.")
        elif base is not None:
            st.markdown(f'Patokan jarak duduk: **{base:.1f} cm**'.replace(".", ",", 1))
        else:
            st.caption("Belum dikalibrasi. Selisih posisi memakai patokan bawaan lampu.")
        st.caption("Lakukan di awal dan **setiap ganti orang atau kursi**: duduk di posisi belajar normal, lalu klik.")
        if st.button("Kalibrasi sekarang", icon=":material/straighten:", width="stretch",
                     disabled=not online or recording or bool(cal), key="ds_calib"):
            if call(client.recorder_calibrate, code):
                st.rerun(scope="fragment")

    # ---------- 3. Rekam ----------
    with right, st.container(key="fl_ds_rec"):
        st.markdown(ui.card_title("Rekam satu kondisi", "record"), unsafe_allow_html=True)
        if recording:
            label = job["label"]
            m = ui.CLASS_META[label]
            st.markdown(f'<span class="fl-chip" style="background:{m["bg"]};color:{m["fg"]}">{ui.esc(m["title"])}</span> '
                        f'&nbsp;<b>{ui.esc(job["next_take_id"])}</b>', unsafe_allow_html=True)
            left_sec = max(0, (job["target"] - job["count"]) * interval)
            st.progress(job["count"] / job["target"],
                        text=f"Merekam {job['count']}/{job['target']} baris · sisa ±{left_sec:.0f} detik. Terus peragakan kondisinya.")
            st.caption(GUIDE[label][0])
            if job.get("recent"):
                df = pd.DataFrame(job["recent"]).rename(columns={
                    "distance_cm": "Jarak", "distance_std": "Gerak", "distance_delta": "Selisih", "light_pct": "Cahaya %",
                    "dock": "Dock", "state": "Status lampu"})
                st.dataframe(df, hide_index=True, height=150)
            if job.get("rejected"):
                st.caption(f"{job['rejected']} bacaan sensor tidak wajar dilewati.")
            if st.button("Batalkan rekaman ini", icon=":material/close:", key="ds_cancel"):
                call(client.recorder_cancel, code)
                st.rerun(scope="fragment")
            return

        if job.get("status") == "saved":
            st.success(f'{job["message"]} Untuk rekaman berikutnya, ganti variasinya (orang, posisi, atau cahaya).', icon=":material/check_circle:")
        elif job.get("status") in ("cancelled", "error"):
            (st.info if job["status"] == "cancelled" else st.error)(job["message"])

        label = st.radio("Kondisi yang direkam", ui.CLASS_ORDER, format_func=lambda k: ui.CLASS_META[k]["title"],
                         horizontal=True, key="ds_label")
        how, tip = GUIDE[label]
        st.markdown(f"**Peragakan:** {how}  \n**Variasi:** {tip}")
        n = st.slider("Jumlah baris", 10, 60, 30, 5, key="ds_n",
                      help="Satu rekaman disarankan 30 baris. Lampu mengirim 1 baris tiap 2–3 detik.")
        mins = f"{n * interval / 60:.1f}".replace(".", ",")
        st.caption(f"Perkiraan waktu ±{mins} menit.")
        if st.button("Mulai rekam", type="primary", icon=":material/fiber_manual_record:", width="stretch",
                     disabled=not online or bool(s.get("calibrating")), key="ds_start"):
            if call(client.recorder_start, code, label, int(n)):
                st.session_state["_ds_waiting"] = True
                st.rerun(scope="fragment")
        if not online:
            st.caption("Tombol aktif setelah lampu tersambung.")


def _manage(summary: dict) -> None:
    client = api()
    with st.container(key="fl_ds_data"):
        st.markdown(ui.card_title("Kelola data", "database"), unsafe_allow_html=True)
        st.caption(f'File: `{summary["path"]}`')
        data = call(client.dataset_csv, default=b"", quiet=True) or b""
        st.download_button("Unduh dataset CSV (untuk Google Colab)", data, summary["file_name"], "text/csv",
                           icon=":material/download:", disabled=not summary["exists"], key="ds_dl")
        takes = summary.get("takes") or []
        if not takes:
            st.caption("Belum ada rekaman.")
            return
        df = pd.DataFrame(takes)
        df["first_utc"] = (pd.to_datetime(df["first_utc"], utc=True, errors="coerce").dt.tz_convert("Asia/Jakarta")
                           .dt.strftime("%d-%m-%Y %H:%M WIB").fillna("-"))
        df = df.rename(columns={"take_id": "Rekaman", "label": "Kondisi", "rows": "Baris", "first_utc": "Direkam"})
        df["Kondisi"] = df["Kondisi"].map(lambda k: ui.CLASS_META.get(k, {}).get("title", k))
        st.dataframe(df, hide_index=True, height=min(320, 38 + 35 * len(df)))
        with st.expander("Hapus rekaman yang salah"):
            ids = [t["take_id"] for t in takes]
            pick = st.selectbox("Pilih rekaman", ids[::-1], key="ds_del_pick")
            sure = st.checkbox(f"Ya, hapus {pick}", key="ds_del_sure")
            if st.button("Hapus", disabled=not sure, key="ds_del"):
                res = call(client.dataset_delete_take, pick)
                if res:
                    st.session_state["ds_del_sure"] = False
                    st.toast(res["message"])
                    st.rerun()


def render() -> None:
    ui.page_header("Rekam Dataset", "Rekam data sensor asli dengan tombol. Data masuk lewat internet, jadi lampu tidak perlu dicolok ke laptop.")
    client = api()
    devs = call(client.admin_devices, default=[]) or []
    codes = [d["device_code"] for d in devs]
    if not codes:
        st.info("Belum ada lampu terdaftar. Daftarkan dulu di Panel Admin, tab Perangkat.", icon=":material/info:")
        return
    if len(codes) > 1:
        code = st.selectbox("Lampu", codes, key="ds_dev")
    else:
        code = codes[0]

    summary = call(client.dataset_summary, default=None)
    if summary:
        _summary(summary)
    st.write("")
    _recorder(code)
    st.write("")
    if summary:
        _manage(summary)
