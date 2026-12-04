"""Live Monitoring (susunan mengikuti mockup): kartu lampu + prediksi, 5 sensor, grafik + pita kelas, event.

Pilihan kanan atas: "Live" = data asli dari lampu lewat MQTT, atau salah satu kondisi (Fokus/Gelap/Gelisah/Pergi)
= Mode Simulasi, model ML di server menebak dari nilai sensor contoh.
"""
from __future__ import annotations

import os

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import ui
from common import EVENT_LABEL, STATE_LABEL, api, call, devices, selected_device, user

REFRESH_SEC = float(os.environ.get("REFRESH_SEC", "3"))
LIVE = "Live"
PRESETS = {
    "Fokus": dict(distance_cm=52.0, distance_std=0.8, distance_delta=-2.0, light_pct=74, dock=True),
    "Gelap": dict(distance_cm=53.0, distance_std=0.9, distance_delta=-1.5, light_pct=12, dock=True),
    "Gelisah": dict(distance_cm=38.0, distance_std=9.5, distance_delta=-14.0, light_pct=70, dock=False),
    "Pergi": dict(distance_cm=138.0, distance_std=3.0, distance_delta=85.0, light_pct=72, dock=True),
}
EVENT_DETAIL = {
    "SESSION_START": "timer berjalan", "AWAY_START": "timer akan dijeda", "AWAY_END": "timer lanjut",
    "TIMER_PAUSE": "menunggu kamu kembali", "DOCK_LIFTED": "kembalikan HP ke dock", "DOCK_RETURNED": "fokus lagi",
    "SESSION_END": "hasil tersimpan", "START_REJECTED": "taruh HP di dock dulu",
}


def _fmt_timer(sec) -> str:
    try:
        s = int(sec)
    except (TypeError, ValueError):
        return "--:--"
    return f"{s // 60:02d}:{s % 60:02d}"


def _chart(rows: list[dict]):
    if not rows:
        return None
    df = pd.DataFrame(rows).tail(60)
    df["t"] = pd.to_datetime(df["timestamp_wib"])
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.86, 0.14], vertical_spacing=0.06)
    fig.add_trace(go.Scatter(x=df["t"], y=df["distance_cm"], name="Jarak (cm)", mode="lines", line=dict(color="#0F766E", width=3, shape="spline"),
                             hovertemplate="%{x|%H:%M:%S} · jarak %{y:.1f} cm<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["t"], y=df["light_pct"], name="Cahaya (%)", mode="lines", line=dict(color="#E0912A", width=3, shape="spline"),
                             hovertemplate="cahaya %{y:.0f}%<extra></extra>"), row=1, col=1)
    # Pita bawah: warna kelas prediksi pada setiap titik waktu
    fig.add_trace(go.Bar(x=df["t"], y=[1] * len(df), marker_color=[ui.meta(l)["bar"] for l in df["label"]], marker_line_width=0,
                         showlegend=False, hovertext=[ui.meta(l)["title"] for l in df["label"]], hovertemplate="%{hovertext}<extra></extra>"),
                  row=2, col=1)
    fig.update_layout(height=300, margin=dict(l=6, r=6, t=34, b=6), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", bargap=0.12,
                      legend=dict(orientation="h", y=1.14, x=1, xanchor="right"), font=dict(family="Plus Jakarta Sans, sans-serif", size=12))
    fig.update_yaxes(gridcolor="#EEF2F1", row=1, col=1)
    fig.update_yaxes(visible=False, row=2, col=1)
    fig.update_xaxes(showgrid=False, row=1, col=1)
    fig.update_xaxes(visible=False, row=2, col=1)
    return fig


def _events_html(evs: list[dict]) -> str:
    if not evs:
        return '<p style="color:#4B5563;font-size:14px;margin:6px 0">Belum ada event dari lampu.</p>'
    items = ""
    for e in evs[:7]:
        t = str(e.get("_recv_wib", ""))[-8:-3]
        typ = e.get("type")
        chip = ""
        if typ == "AWAY_START":
            by_ml = e.get("by") == "ml"
            chip = (f' <span class="fl-chip" style="background:{"#F3E5F5" if by_ml else "#EEF2F1"};color:{"#7B1FA2" if by_ml else "#4B5563"}">'
                    f'{"oleh model ML" if by_ml else "oleh sensor jarak"}</span>')
        items += (f'<li style="display:flex;gap:14px;font-size:14px;line-height:1.5"><span style="color:#4B5563;flex:none;font-variant-numeric:tabular-nums">'
                  f'{ui.esc(t)}</span><span><b>{ui.esc(EVENT_LABEL.get(typ, typ))}</b> · {ui.esc(EVENT_DETAIL.get(typ, ""))}{chip}</span></li>')
    return f'<ul style="list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:12px">{items}</ul>'


def _status_chip(mode: str, live: dict | None) -> str:
    if mode != LIVE:
        return '<span class="fl-chip" style="background:#FFF4DB;color:#6B4600">Mode Simulasi</span>'
    if not live:
        return '<span class="fl-chip" style="background:#EEF2F1;color:#4B5563">Belum ada lampu</span>'
    if live.get("online"):
        ago = live.get("last_seen_sec") or 0
        return (f'<span class="fl-chip" style="background:#E3F6EC;color:#1E7A4C"><span class="fl-dot" style="background:#10B981"></span>'
                f'Online · update {ago:.0f} detik lalu</span>')
    return '<span class="fl-chip" style="background:#EEF2F1;color:#4B5563"><span class="fl-dot" style="background:#9CA3AF"></span>Offline</span>'


def _lamp_box(pred: dict | None, timer: str, sub: str, state_label: str, code: str | None, animate: bool, simulated: bool) -> None:
    label = pred.get("label") if pred else None
    oled = (pred or {}).get("actuator", {}).get("oled_text") or "AI:-"
    with st.container(key="fl_lampbox"):
        st.markdown(ui.lamp_ring(label, oled, timer, sub, state_label, code or "simulasi", animate), unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3, vertical_alignment="bottom")
        disabled = code is None or simulated
        dur = c3.selectbox("Durasi", [25, 30, 45, 60, 15, 5], format_func=lambda m: f"{m} mnt", key="dur_live",
                           label_visibility="collapsed", disabled=disabled)
        if c1.button("Mulai", type="primary", width="stretch", disabled=disabled, key="lamp_start"):
            if call(api().session_cmd, code, "start", duration_min=float(dur)):
                st.toast("Perintah mulai dikirim ke lampu.")
        if c2.button("Berhenti", width="stretch", disabled=disabled, key="lamp_stop"):
            if call(api().session_cmd, code, "stop"):
                st.toast("Perintah berhenti dikirim.")


@st.fragment(run_every=REFRESH_SEC)
def _page(code: str | None) -> None:
    client = api()
    first = st.session_state.pop("_live_anim", False)  # animasi muncul hanya saat halaman baru dibuka

    options = [LIVE, *PRESETS]
    mode = st.session_state.get("live_mode") or (LIVE if code else "Fokus")
    live = call(client.live, code, default=None, quiet=True) if (code and mode == LIVE) else None

    left, right = st.columns([3, 2], vertical_alignment="bottom")
    name = next((d["name"] for d in devices() if d["device_code"] == code), None)
    left.markdown(
        f'<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><h1 class="fl-page-h1">'
        f'Live Monitoring</h1>{_status_chip(mode, live)}</div><p style="margin:4px 0 0;font-size:14px;color:#4B5563">'
        f'{ui.esc(f"{name} · {code}" if code else "Belum ada lampu tertaut")} · prediksi diperbarui tiap {REFRESH_SEC:.0f} detik</p>',
        unsafe_allow_html=True)
    with right:
        st.markdown('<div class="fl-live-src">Data asli atau coba kondisi (Mode Simulasi)</div>',
                    unsafe_allow_html=True)
        st.segmented_control("Sumber", options, default=mode, key="live_mode", label_visibility="collapsed")

    if mode == LIVE and not code:
        st.info("Belum ada lampu terdaftar. Daftarkan di **Panel Admin → Perangkat**, atau pilih salah satu kondisi di kanan atas "
                "untuk Mode Simulasi.")
        return

    simulated = mode != LIVE
    if simulated:
        feats = dict(PRESETS[mode])
        with st.expander("Atur nilai sensor sendiri", icon=":material/tune:"):
            c1, c2 = st.columns(2)
            feats["distance_cm"] = c1.slider("Jarak (cm)", 10.0, 200.0, feats["distance_cm"], 0.5, key=f"s_d_{mode}")
            feats["distance_std"] = c1.slider("Gerak / variasi", 0.0, 15.0, feats["distance_std"], 0.1, key=f"s_s_{mode}")
            feats["distance_delta"] = c1.slider("Selisih posisi (cm)", -60.0, 120.0, feats["distance_delta"], 0.5, key=f"s_x_{mode}")
            feats["light_pct"] = c2.slider("Cahaya (%)", 0, 100, int(feats["light_pct"]), key=f"s_l_{mode}")
            feats["dock"] = c2.toggle("HP di dock", feats["dock"], key=f"s_k_{mode}")
            send = c2.toggle(f"Terapkan juga ke lampu {code}" if code else "Terapkan ke lampu (belum ada lampu)", key="sim_send",
                             disabled=code is None)
        # Prediksi ulang hanya bila nilai berubah (fragmen ini berjalan tiap beberapa detik)
        sig = (tuple(sorted(feats.items())), bool(send))
        if st.session_state.get("_sim_sig") != sig:
            st.session_state["_sim_pred"] = call(client.predict, **feats, device_code=code if send else None,
                                                 send_to_device=bool(send and code), default=None)
            st.session_state["_sim_sig"] = sig
        pred = st.session_state.get("_sim_pred")
        tele, timer, sub, state_label = feats, "25:00", "contoh timer", "SIMULASI"
        chart_rows = call(client.predictions, 60, f"sim-{user().get('username', '')}", default=[], quiet=True) or []
        evs: list[dict] = []
    else:
        if live and not live["mqtt"]["connected"]:
            st.markdown('<div class="fl-warn">Server belum tersambung ke broker MQTT. Cek isian EMQX di <code>backend-fastapi/.env</code>, '
                        'atau pilih salah satu kondisi di kanan atas untuk Mode Simulasi.</div>', unsafe_allow_html=True)
        elif live and not live["online"]:
            st.markdown(f'<div class="fl-warn">Lampu <b>{ui.esc(code)}</b> offline. Pastikan ESP32 menyala dan tersambung WiFi.</div>',
                        unsafe_allow_html=True)
        live = live or {}
        pred = live.get("prediction")
        tele = live.get("telemetry") or {}
        status = live.get("status") or {}
        state = live.get("state") or "IDLE"
        target = status.get("target_s")
        timer = _fmt_timer(tele.get("remaining_s", status.get("remaining_s")))
        sub = f"sisa dari {_fmt_timer(target)}" if target else "timer"
        state_label = STATE_LABEL.get(state, state)
        chart_rows = call(client.predictions, 60, code, default=[], quiet=True) or []
        evs = call(client.events, code, 10, default=[], quiet=True) or []

    a, b = st.columns([1, 1.45], gap="medium", vertical_alignment="center")
    with a:
        _lamp_box(pred, timer, sub, state_label, code, first, simulated)
    b.markdown(ui.prediction_card(pred, first), unsafe_allow_html=True)
    st.markdown(ui.sensor_tiles((pred or {}).get("features") or tele, first), unsafe_allow_html=True)

    g, e = st.columns([1.55, 1], gap="medium")
    with g, st.container(key="fl_chartbox"):
        st.markdown(ui.card_title("Grafik 2 menit terakhir", "chart"), unsafe_allow_html=True)
        fig = _chart(chart_rows)
        if fig:
            st.plotly_chart(fig, config={"displayModeBar": False}, key="live_chart")
            st.caption("Pita bawah = kelas prediksi tiap 2 detik (hijau fokus · kuning cahaya kurang · oranye terganggu · ungu pergi)")
        else:
            st.caption("Grafik muncul setelah prediksi pertama masuk.")
    with e, st.container(key="fl_eventbox"):
        st.markdown(ui.card_title("Event terbaru", "bell", "margin-bottom:12px")
                    + (_events_html(evs) if not simulated else '<p style="color:#4B5563;font-size:14px">Event muncul dari lampu asli, '
                       'bukan dari Mode Simulasi.</p>'), unsafe_allow_html=True)


def render() -> None:
    devs = devices()
    code = selected_device()
    if len(devs) > 1:
        st.selectbox("Pilih lampu", [d["device_code"] for d in devs], key="device_code",
                     format_func=lambda c: next((f"{d['name']} ({c})" for d in devs if d["device_code"] == c), c))
    st.session_state["_live_anim"] = True
    _page(code)
