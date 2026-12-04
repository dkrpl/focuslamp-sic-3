"""Beranda: sapaan, progres hari ini, status lampu, kebiasaan, insight AI, aktivitas terbaru."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import streamlit as st

import ui
from common import PAGES, RESULT_LABEL, STATE_LABEL, api, call, devices, selected_device, user

WIB = timezone(timedelta(hours=7))
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


def _greeting(now: datetime) -> str:
    h = now.hour
    return "Selamat pagi" if h < 11 else "Selamat siang" if h < 15 else "Selamat sore" if h < 18 else "Selamat malam"


def _go_live() -> None:
    st.switch_page(PAGES["live"])


def render() -> None:
    client = api()
    u = user()
    now = datetime.now(WIB)
    first_name = (u.get("full_name") or u.get("username") or "").split(" ")[0]

    with st.container(key="fl_home_head"):
        head, btn = st.columns([3, 1], vertical_alignment="bottom")
        head.markdown(f'<div class="fl-anim"><div class="fl-date">{HARI[now.weekday()]}, {now.day} {BULAN[now.month - 1]} {now.year}</div>'
                      f'<h1 class="fl-hello">{_greeting(now)}, {ui.esc(first_name)}</h1></div>', unsafe_allow_html=True)
        if btn.button("Mulai Sesi Fokus", type="primary", icon=":material/play_arrow:", width="stretch", key="home_start"):
            _go_live()

    stats = call(client.stats_weekly, default=None) or {}
    gam = stats.get("gamification", {})
    goal = int(stats.get("daily_goal_min", u.get("daily_goal_min", 60)))
    today = float(stats.get("today_focus_min", 0))
    pct = float(stats.get("today_goal_pct", 0))
    done_today = (stats.get("days") or [{}])[-1].get("completed", 0)

    c1, c2 = st.columns([1.55, 1], gap="medium")
    with c1, st.container(key="fl_hero"):
        st.markdown(
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">'
            f'<b style="font-size:20px">Progres Hari Ini</b><span class="fl-chip" style="background:rgba(255,255,255,0.14);'
            f'border:1px solid rgba(255,255,255,0.35)" data-count>{today:.0f} / {goal} mnt ({pct:.0f}%)</span></div>'
            f'<div class="fl-anim"><div class="fl-bar" style="margin-top:16px;background:rgba(255,255,255,0.18)">'
            f'<div style="width:{max(pct, 2):.0f}%;background:linear-gradient(90deg,#5EEAD4,#FFFFFF)"></div></div></div>'
            f'<div class="fl-hero-tiles"><div><small>Menit fokus</small><b data-count>{today:.0f}m</b></div>'
            f'<div><small>Sesi tuntas</small><b data-count>{done_today}</b></div>'
            f'<div><small>Target harian</small><b data-count>{goal}m</b></div></div>'
            f'<div style="border-top:1px solid rgba(255,255,255,0.16);margin-top:18px"></div>',
            unsafe_allow_html=True,
        )
        f1, f2 = st.columns([2, 1], vertical_alignment="center")
        f1.markdown(f'<span style="display:inline-flex;align-items:center;gap:6px;font-size:14px;color:#D7F3EA">{ui.icon("timer", 17)}'
                    'Durasi bawaan: 25 menit</span>', unsafe_allow_html=True)
        if f2.button("Mulai Sesi", icon=":material/arrow_forward:", key="hero_start", width="stretch"):
            _go_live()

    with c2, st.container(key="fl_dev"):
        code = selected_device()
        devs = devices()
        if code:
            live = call(client.live, code, default=None, quiet=True) or {}
            online = bool(live.get("online"))
            name = next((d["name"] for d in devs if d["device_code"] == code), code)
            last = live.get("state") or next((d["last_state"] for d in devs if d["device_code"] == code), "")
            state = STATE_LABEL.get(last, last or "belum ada data")
            chip = (f'<span class="fl-chip" style="background:{"#E3F6EC" if online else "#F1F5F4"};color:{"#1E7A4C" if online else "#4B5563"}">'
                    f'<span class="fl-dot" style="background:{"#10B981" if online else "#9CA3AF"}"></span>{"Online" if online else "Offline"}</span>')
            body = (f'<p style="margin:12px 0 0;font-size:14px;color:#374151"><b>{ui.esc(name)}</b> ({ui.esc(code)})<br>'
                    f'Status: {ui.esc(state)}{"" if live.get("mqtt", {}).get("connected") else " · server belum tersambung MQTT"}</p>')
        else:
            chip = '<span class="fl-chip" style="background:#F1F5F4;color:#4B5563"><span class="fl-dot" style="background:#9CA3AF"></span>Belum ada lampu</span>'
            body = ('<p style="margin:12px 0 0;font-size:14px;color:#374151">Belum ada lampu FocusLamp terdaftar. '
                    'Daftarkan di Panel Admin, atau coba dulu lewat Mode Simulasi di Live Monitoring.</p>')
        st.markdown(f'{ui.card_title("Status Lampu", "bulb")}<div style="margin-top:12px">{chip}</div>{body}',
                    unsafe_allow_html=True)
        st.page_link(PAGES["perangkat"], label="Kelola perangkat", icon=":material/arrow_forward:")

    c3, c4 = st.columns([1.1, 1], gap="medium")
    with c3, st.container(key="fl_habit"):
        n_badge = len(gam.get("badges", []))
        st.markdown(
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">{ui.card_title("Kebiasaan & Progres", "trend")}'
            f'<span style="font-size:14px;color:#374151;font-weight:600;white-space:nowrap">{n_badge}/4 badge</span></div>'
            f'<div class="fl-mini-grid">'
            f'<div class="fl-mini"><small>Streak</small><b data-count>{gam.get("current_streak", 0)} hari</b></div>'
            f'<div class="fl-mini"><small>Focus Score</small><b data-count>{gam.get("focus_score", 0)}</b></div>'
            f'<div class="fl-mini"><small>Sesi minggu ini</small><b data-count>{stats.get("week_sessions", 0)}</b></div></div>'
            f'<div style="display:flex;justify-content:space-between;font-size:13px;color:#374151;margin-top:14px"><span>Sesi tuntas minggu ini</span>'
            f'<b>{stats.get("week_completion_pct", 0):.0f}%</b></div><div class="fl-anim"><div class="fl-bar" style="margin-top:6px">'
            f'<div style="width:{max(stats.get("week_completion_pct", 0), 2):.0f}%;background:#0F766E"></div></div></div>',
            unsafe_allow_html=True,
        )
    with c4, st.container(key="fl_insight"):
        rec = call(client.recommendation, default={}, quiet=True) or {}
        if rec.get("ok"):
            text = ui.strip_md_bold(rec["poin"][0])
            head2 = f'Coba sesi <b>{rec["durasi_saran_min"]} menit</b> minggu ini'
        else:
            text = ui.esc(rec.get("pesan", "Selesaikan minimal 3 sesi supaya AI bisa membaca pola belajarmu."))
            head2 = "Insight personal belum tersedia"
        st.markdown(f'{ui.card_title("Insight AI", "sparkles")}<p style="margin:12px 0 6px;font-size:18px;font-weight:800;color:#0F172A">'
                    f'{head2}</p><p style="margin:0;font-size:14px;color:#374151;line-height:1.55">{text}</p>'
                    '<p style="margin:12px 0 0;font-size:13px;color:#0F4F47;font-weight:700">Tanya lebih lanjut lewat tombol Tanya AI di pojok kanan bawah.</p>',
                    unsafe_allow_html=True)

    with st.container(key="fl_recent"):
        rows = call(client.sessions, 5, default=[], quiet=True) or []
        top, link = st.columns([3, 1], vertical_alignment="center")
        top.markdown(ui.card_title("Aktivitas Terbaru", "history"), unsafe_allow_html=True)
        link.page_link(PAGES["riwayat"], label="Lihat semua", icon=":material/arrow_forward:")
        if not rows:
            st.markdown('<p style="text-align:center;color:#4B5563;font-size:14px;margin:10px 0">Belum ada sesi. Mulai sesi pertamamu dari lampu '
                        'atau tombol Mulai Sesi Fokus.</p>', unsafe_allow_html=True)
        else:
            items = ""
            for r in rows:
                ok = r["result"] == "SELESAI"
                items += (f'<div class="fl-act"><span><b>{r["start_wib"]}</b> · {r["focus_min"]:.0f} dari {r["target_min"]:.0f} menit</span>'
                          f'<span class="fl-chip" style="background:{"#E3F6EC" if ok else "#FDE8E8"};color:{"#1E7A4C" if ok else "#B42318"}">'
                          f'{RESULT_LABEL.get(r["result"], r["result"])}</span></div>')
            st.markdown(items, unsafe_allow_html=True)
