"""Evaluasi Model ML (Random Forest): metrik, confusion matrix, skor per kondisi, pengaruh sensor."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ui
from common import api, call

SHORT = {"OPTIMAL_FOCUS": "Fokus", "LOW_LIGHT_RISK": "Cahaya kurang", "DISTRACTED": "Terganggu", "AWAY": "Pergi"}
FEATURE_NAME = {"distance_cm": "Jarak", "distance_std": "Gerak (variasi)", "distance_delta": "Selisih posisi",
                "light_pct": "Cahaya", "dock": "HP di dock"}
LAYOUT = dict(plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", font=dict(family="Plus Jakarta Sans, sans-serif"))


def _pct(v) -> str:
    return f"{float(v) * 100:.0f}%" if v is not None else "–"


def render() -> None:
    data = call(api().model_metrics, default=None)
    ui.page_header("Evaluasi Model ML", "Data dibagi per rekaman: model diuji dengan rekaman yang belum pernah dilihatnya.")
    if not data:
        return
    if not data["ready"]:
        st.error(data.get("load_error") or "Model belum ada. Jalankan training dulu (lihat ml/PANDUAN_ML.md).")
        return
    m = data.get("metrics") or {}
    if not data.get("is_real_sensor_data"):
        st.markdown('<div class="fl-warn">Model ini masih <b>DUMMY</b> (dilatih dari data contoh, bukan rekaman sensor asli). '
                    'Ganti dengan hasil training dari data sensor asli.</div>',
                    unsafe_allow_html=True)
        st.write("")
    ui.kpi_row([
        ui.kpi("Algoritma", "Random Forest", f'{(m.get("model_params") or {}).get("n_estimators", 150)} pohon keputusan'),
        ui.kpi("Akurasi", _pct(m.get("accuracy")), "data uji"),
        ui.kpi("F1-score", _pct(m.get("f1_macro")), "rata-rata 4 kelas"),
        ui.kpi("Jumlah data", f'{m.get("total_rows", 0):,}'.replace(",", "."), "baris sensor"),
        ui.kpi("Validasi silang", f'{_pct(m.get("cv_f1_macro_mean"))} ± {float(m.get("cv_f1_macro_std") or 0) * 100:.0f}', "per rekaman"),
    ])
    st.write("")
    c1, c2 = st.columns([1.3, 1], gap="medium")
    with c1:
        ui.section("Confusion matrix", "grid")
        st.caption("Baris = kondisi sebenarnya · kolom = tebakan model · diagonal = tebakan benar")
        labels = m.get("labels") or list(SHORT)
        cm = m.get("confusion_matrix") or []
        if cm:
            names = [SHORT.get(l, l) for l in labels]
            fig = go.Figure(go.Heatmap(z=cm, x=names, y=names, colorscale=[[0, "#ECF7F4"], [1, "#0F766E"]], showscale=False,
                                       text=cm, texttemplate="%{text}", textfont=dict(size=16),
                                       hovertemplate="Sebenarnya %{y}<br>Ditebak %{x}: %{z}<extra></extra>"))
            fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10), **LAYOUT)
            fig.update_yaxes(autorange="reversed")
            st.plotly_chart(fig, config={"displayModeBar": False})
    with c2:
        ui.section("Skor per kondisi (F1)", "target")
        rep = m.get("classification_report") or {}
        per = [(SHORT[k], float(v.get("f1-score") or 0)) for k, v in rep.items() if isinstance(v, dict) and k in SHORT]
        if per:
            fig = go.Figure(go.Bar(x=[v * 100 for _, v in per], y=[n for n, _ in per], orientation="h", marker_cornerradius=6,
                                   marker_color="#0F766E", text=[f"{v * 100:.0f}%" for _, v in per], textposition="outside"))
            fig.update_layout(height=190, margin=dict(l=10, r=14, t=10, b=10), xaxis=dict(range=[0, 128], visible=False), **LAYOUT)
            fig.update_yaxes(autorange="reversed")
            st.plotly_chart(fig, config={"displayModeBar": False})
        ui.section("Sensor paling berpengaruh", "bars")
        fi = m.get("feature_importance") or {}
        if fi:
            items = sorted(fi.items(), key=lambda kv: kv[1])
            fig = go.Figure(go.Bar(x=[v * 100 for _, v in items], y=[FEATURE_NAME.get(k, k) for k, _ in items], orientation="h",
                                   marker_color="#E0912A", marker_cornerradius=6, text=[f"{v * 100:.0f}%" for _, v in items],
                                   textposition="outside"))
            top = max([v * 100 for _, v in items] + [1])
            fig.update_layout(height=220, margin=dict(l=10, r=30, t=10, b=10), xaxis=dict(visible=False, range=[0, top * 1.22]), **LAYOUT)
            st.plotly_chart(fig, config={"displayModeBar": False})
    with st.expander("Cara kerja Random Forest", icon=":material/account_tree:"):
        st.markdown(
            "Random Forest berisi banyak **pohon keputusan** kecil. Tiap pohon melihat data sensor (jarak, gerak, "
            "selisih posisi, cahaya, HP di dock) lalu menebak kondisi pengguna. Tebakan yang paling banyak dipilih "
            "menjadi hasil akhir. Karena banyak pohon yang \"voting\", hasilnya lebih stabil daripada satu pohon saja.")
        st.caption("Di lampu (ESP32) juga ada versi mini dari Edge Impulse supaya lampu tetap bisa menebak walau internet putus.")
    with st.expander("Detail per kelas & cara data dibagi", icon=":material/table_chart:"):
        st.write(m.get("split_method", "-"))
        rep = m.get("classification_report") or {}
        rows = [{"Kelas": SHORT.get(k, k), "Presisi": v.get("precision"), "Recall": v.get("recall"), "F1": v.get("f1-score"),
                 "Jumlah": v.get("support")} for k, v in rep.items() if isinstance(v, dict) and k in SHORT]
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True)
        st.caption(f'Dilatih: {m.get("trained_at_utc", "-")} UTC')
