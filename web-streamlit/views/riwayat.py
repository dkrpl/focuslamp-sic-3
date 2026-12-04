"""Riwayat & Progres: ringkasan 7 hari, saran durasi, badge, daftar sesi, refleksi."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ui
from common import REASON_LABEL, RESULT_LABEL, api, call


def _week_chart(days: list[dict], goal: int):
    fig = go.Figure()
    colors = ["#0F766E" if i == len(days) - 1 else ("#1E8E55" if d["focus_min"] >= goal else "#9ED9CB") for i, d in enumerate(days)]
    labels = [("Hari ini" if i == len(days) - 1 else d["day"]) for i, d in enumerate(days)]
    fig.add_trace(go.Bar(x=labels, y=[d["focus_min"] for d in days], marker_color=colors, marker_cornerradius=8,
                         text=[f'{d["focus_min"]:.0f}m' if d["focus_min"] else "" for d in days], textposition="outside",
                         hovertemplate="%{x}: %{y:.0f} menit<extra></extra>"))
    fig.add_hline(y=goal, line_dash="dash", line_color="#E0912A", annotation_text=f"Target {goal} mnt", annotation_position="top left")
    fig.update_layout(height=280, margin=dict(l=10, r=10, t=20, b=10), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF",
                      showlegend=False, font=dict(family="Plus Jakarta Sans, sans-serif"))
    fig.update_yaxes(gridcolor="#EEF2F1", title=None)
    return fig


def _rec_card(rec: dict, preview: bool) -> str:
    if not rec.get("ok"):
        return (f'<div class="fl-card"><div style="font-size:12px;font-weight:800;color:#0F766E;letter-spacing:0.06em">SARAN DURASI</div>'
                f'<p style="margin:8px 0 0">{ui.esc(rec.get("pesan"))}</p></div>')
    poin = "".join(f"<li>{ui.strip_md_bold(p)}</li>" for p in rec.get("poin", []))
    tag = '<span class="fl-chip" style="background:#FDE68A;color:#6B4600">DATA CONTOH</span>' if preview else ""
    return (
        '<div style="background:linear-gradient(160deg,#1F6F62,#0F3F38);color:#FFFFFF;border-radius:22px;padding:22px 24px">'
        f'<div style="display:flex;gap:8px;align-items:center"><span style="font-size:12px;font-weight:800;color:#5EEAD4;letter-spacing:0.06em">'
        f'SARAN DURASI MINGGU INI</span>{tag}</div>'
        f'<div style="display:flex;align-items:baseline;gap:10px;margin:8px 0"><span style="font-size:50px;font-weight:800;line-height:1">'
        f'{rec["durasi_saran_min"]}</span><span style="color:#BFE9DE;font-weight:600">menit · sekarang {rec["durasi_sekarang_min"]} menit</span></div>'
        f'<ul style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:8px;font-size:14px;line-height:1.5;color:#E6FFF7">{poin}</ul></div>'
    )


def _badges(gam: dict) -> str:
    all_badges = [("FIRST_FOCUS", "First Focus", "Sesi pertama tuntas"), ("ZERO_DISTRACTION_5", "Anti Angkat HP", "5 sesi tanpa angkat HP"),
                  ("STREAK_7", "7-Day Streak", "7 hari berturut-turut"), ("BOOKWORM_100", "Bookworm 100", "100 halaman tercatat")]
    got = {b["code"] for b in gam.get("badges", [])}
    out = ""
    for code, name, desc in all_badges:
        on = code in got
        out += (f'<div style="display:flex;align-items:center;gap:10px;padding:10px 14px;border-radius:16px;'
                f'background:{"#FFFFFF" if on else "#EAF1EF"};opacity:{1 if on else 0.7}">'
                f'<span style="width:30px;height:30px;border-radius:50%;flex:none;display:inline-flex;align-items:center;justify-content:center;'
                f'background:{"#E3F6EC" if on else "#DCE5E2"};color:{"#1E7A4C" if on else "#6B7280"}">{ui.icon("award" if on else "lock", 16)}</span>'
                f'<span style="display:flex;flex-direction:column"><b style="font-size:14px">{name}</b>'
                f'<span style="font-size:12px;color:#4B5563">{desc if on else "Belum terbuka · " + desc}</span></span></div>')
    return f'<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(min(230px,100%),1fr));gap:10px">{out}</div>'


def render() -> None:
    ui.page_header("Riwayat & Progres", "Hanya data milikmu · 7 hari terakhir")
    client = api()
    stats = call(client.stats_weekly, default=None)
    if not stats:
        return
    gam = stats["gamification"]
    ui.kpi_row([
        ui.kpi("Fokus hari ini", f'{stats["today_focus_min"]:.0f} / {stats["daily_goal_min"]} mnt', "target harian", stats["today_goal_pct"]),
        ui.kpi("Streak harian", f'{gam["current_streak"]} hari', f'terpanjang {gam["longest_streak"]} hari'),
        ui.kpi("Focus Score", f'{gam["focus_score"]} / 100', "dari sesi tuntas, HP diangkat, dan pergi"),
        ui.kpi("Minggu ini", f'{stats["week_sessions"]} sesi', f'{stats["week_completion_pct"]:.0f}% tuntas'),
    ])
    st.write("")
    c1, c2 = st.columns([1.6, 1], gap="medium")
    with c1:
        with st.container(border=False):
            ui.section("Menit fokus per hari", "chart")
            st.plotly_chart(_week_chart(stats["days"], stats["daily_goal_min"]), config={"displayModeBar": False})
    with c2:
        rec = call(client.recommendation, default={"ok": False, "pesan": "Saran belum bisa dihitung."})
        preview = False
        if not rec.get("ok"):
            preview = st.toggle("Lihat contoh saran (data contoh)", key="rec_preview")
            if preview:
                rec = call(client.recommendation, True, default=rec)
        st.markdown(_rec_card(rec, preview), unsafe_allow_html=True)

    ui.section("Badge", "award")
    st.markdown(_badges(gam), unsafe_allow_html=True)

    ui.section("Sesi belajar", "calendar")
    rows = call(client.sessions, default=[]) or []
    if not rows:
        st.caption("Belum ada sesi. Mulai sesi dari lampu atau dari halaman Live.")
        return
    df = pd.DataFrame(rows)
    view = pd.DataFrame({
        "Waktu": df["start_wib"], "Target (mnt)": df["target_min"], "Fokus (mnt)": df["focus_min"],
        "Hasil": df["result"].map(lambda r: RESULT_LABEL.get(r, r)),
        "Alasan": df["end_reason"].map(lambda r: REASON_LABEL.get(r, r)),
        "Pergi": df["away_count"], "HP diangkat": df["dock_lift_count"], "Demo": df["demo"].map(lambda d: "Ya" if d else ""),
        "Catatan": df["user_end_note"].fillna(""),
    })
    st.dataframe(view, hide_index=True, height=min(420, 38 + 35 * len(view)))
    st.download_button("Unduh CSV", view.to_csv(index=False).encode("utf-8"), "riwayat_focuslamp.csv", "text/csv", icon=":material/download:")

    with st.expander("Tulis refleksi & catatan baca untuk satu sesi", icon=":material/edit_note:"):
        opts = {r["id"]: f'{r["start_wib"]} · {r["focus_min"]:.0f} mnt · {RESULT_LABEL.get(r["result"], r["result"])}' for r in rows}
        with st.form("form_refleksi", clear_on_submit=True):
            sid = st.selectbox("Sesi", list(opts), format_func=opts.get)
            tag = st.selectbox("Bagaimana sesinya?", ["lancar", "ngantuk", "terganggu HP", "terganggu orang/suara", "materi sulit"])
            note = st.text_area("Catatan singkat", max_chars=500)
            b1, b2 = st.columns([2, 1])
            book = b1.text_input("Judul buku/materi (opsional)")
            pages = b2.number_input("Halaman dibaca", 0, 2000, 0)
            if st.form_submit_button("Simpan", type="primary"):
                res = call(client.reflection, sid, end_tag=tag, end_note=note, book_title=book, pages_read=int(pages))
                if res:
                    st.success(res["message"])
