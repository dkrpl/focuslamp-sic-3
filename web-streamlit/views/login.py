"""Halaman Masuk dashboard (khusus admin). Pengguna biasa mendaftar & memakai aplikasi Android.

Laptop: panel karakter bertepi miring di kiri + form putih di kanan.
HP: panel karakter penuh di atas, form putih seperti lembaran bersudut bulat yang naik menutupi panel.
"""
from __future__ import annotations

import json
import os

import streamlit as st

import ui
from api_client import ApiError, FocusApi
from common import health

CAPTIONS = [
    ("OPTIMAL_FOCUS", "Duduk tenang dan HP di dock: lampu putih stabil"),
    ("LOW_LIGHT_RISK", "Ruangan gelap: lampu otomatis lebih terang"),
    ("DISTRACTED", "Gelisah atau HP diangkat: lampu kuning berkedip"),
    ("AWAY", "Tidak ada di meja: timer dijeda oleh model ML"),
]
LINKS = [  # isi alamatnya di web-streamlit/.env (opsional)
    ("Kode sumber", os.environ.get("REPO_URL", ""), '<path d="M8 7l-5 5 5 5"/><path d="M16 7l5 5-5 5"/>'),
    ("Video demo", os.environ.get("VIDEO_URL", ""), '<path d="M7 4.5v15l13-7.5z" fill="currentColor"/>'),
    ("Laporan proyek", os.environ.get("REPORT_URL", ""), '<path d="M4 19.5V5a2 2 0 0 1 2-2h12v16H6a2 2 0 0 0-2 2"/><path d="M8 7h6"/>'),
]
BULB = ('<svg width="30" height="34" viewBox="0 0 58 64" fill="none" stroke="#0F172A" stroke-width="3.4" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true"><path d="M8 18a26 26 0 0 1 42 0"/><path d="M14 23a18 18 0 0 1 30 0"/>'
        '<path d="M29 20a14 14 0 0 0-9 24.5c1.5 1.4 2.5 3.3 2.5 5.5h13c0-2.2 1-4.1 2.5-5.5A14 14 0 0 0 29 20z"/>'
        '<path d="M23 55h12"/><path d="M25 60h8"/></svg>')


def _art_panel() -> str:
    caps = [{"t": ui.CLASS_META[k]["title"], "d": d, "c": ui.CLASS_META[k]["dot"]} for k, d in CAPTIONS]
    first = caps[0]
    img = ui.asset_data_uri("karakter.webp")
    return f"""
<div class="fl-login-art" id="fl-art">
  <div class="fl-ring1"></div><div class="fl-ring2"></div>
  <div class="fl-scrim-t"></div><div class="fl-scrim-b"></div>
  <div class="top"><span>SIC Batch 8 · Stage 3</span><span class="lang">ID</span></div>
  <div class="ped"></div>
  <img src="{img}" alt="Maskot FocusLamp: siswa berjaket hijau di samping lampu FocusLamp">
  <div class="cap">
    <div class="capcard">
      <span class="ico"><i></i></span>
      <span class="txt"><b><span class="fl-dot" id="fl-cap-dot" style="background:{first['c']};box-shadow:0 0 10px {first['c']}"></span><span id="fl-cap-t">{first['t']}</span></b>
      <small id="fl-cap-d">{ui.esc(first['d'])}</small></span>
    </div>
    <button type="button" class="arw prev" id="fl-prev" aria-label="Kondisi sebelumnya"></button>
    <button type="button" class="arw" id="fl-next" aria-label="Kondisi berikutnya"></button>
  </div>
</div>
<script>
(function() {{
  const caps = {json.dumps(caps)};
  let i = 0;
  function show(n) {{
    i = (n + caps.length) % caps.length;
    const c = caps[i];
    const t = document.getElementById('fl-cap-t'), d = document.getElementById('fl-cap-d'), dot = document.getElementById('fl-cap-dot');
    if (!t) return;
    t.textContent = c.t; d.textContent = c.d; dot.style.background = c.c; dot.style.boxShadow = '0 0 10px ' + c.c;
  }}
  if (window.__flCapTimer) clearInterval(window.__flCapTimer);
  window.__flCapTimer = setInterval(() => show(i + 1), 4500);
  const p = document.getElementById('fl-prev'), n = document.getElementById('fl-next');
  if (p) p.onclick = () => show(i - 1);
  if (n) n.onclick = () => show(i + 1);
}})();
</script>
"""


def _footer() -> str:
    icons = ""
    for label, url, path in LINKS:
        href = ui.esc(url) if url else "#"
        icons += (f'<a class="fl-ico" href="{href}" target="_blank" rel="noopener" aria-label="{label}" title="{label}">'
                  f'<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
                  f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{path}</svg></a>')
    return (f'<div class="fl-login-foot"><div class="fl-icos">{icons}</div>'
            '<span>The Matrix Team · Universitas Nusantara PGRI Kediri · 2026</span></div>')


def _finish_login(data: dict) -> bool:
    """Dashboard web khusus admin. Akun pengguna biasa diarahkan ke aplikasi Android."""
    if (data.get("user") or {}).get("role") != "admin":
        st.session_state["_not_admin"] = True
        return False
    st.session_state.pop("_not_admin", None)
    st.session_state["token"] = data["access_token"]
    st.session_state["user"] = data["user"]
    st.rerun()
    return True


def _form() -> None:
    st.markdown(f'<div class="fl-brand">{BULB}<span>FocusLamp</span></div>'
                '<h1 class="fl-login-h1">Dashboard Admin</h1>'
                '<p class="fl-login-sub">Ruang kendali tim: monitoring lampu, dataset, model ML, dan pengguna.</p>',
                unsafe_allow_html=True)

    client = FocusApi()
    with st.form("form_masuk"):
        ident = st.text_input("Email atau username", placeholder="admin")
        pwd = st.text_input("Password", type="password", placeholder="password admin")
        st.markdown('<div class="fl-forgot">Pengguna biasa? <b>Pakai aplikasi Android</b></div>', unsafe_allow_html=True)
        ok = st.form_submit_button("Masuk", type="primary", width="stretch")
    if ok:
        try:
            _finish_login(client.login(ident, pwd))
        except ApiError as e:
            st.error(e.message)
    if st.session_state.get("_not_admin"):
        st.info("Akun ini akun pengguna. Dashboard web khusus admin; silakan pakai **aplikasi Android FocusLamp** "
                "untuk sesi fokus, riwayat, dan Tanya AI.", icon=":material/smartphone:")

    h = health(client.base_url)
    if h:
        ml = "model ML siap" if h["ml"]["ready"] else "model ML belum ada"
        st.markdown(f'<div class="fl-server ok"><span class="fl-dot" style="background:#10B981"></span>Server tersambung · {ml}</div>',
                    unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="fl-warn">Server FocusLamp belum bisa dihubungi di <code>{ui.esc(client.base_url)}</code>. '
                    'Periksa isian <code>API_MODE</code> di <code>web-streamlit/.env</code> (bawaan: <code>local</code>).</div>',
                    unsafe_allow_html=True)
    st.markdown(_footer(), unsafe_allow_html=True)


def render() -> None:
    with st.container(key="fl_login"):
        left, right = st.columns([1.05, 1], gap="large", vertical_alignment="center")
        with left:
            st.html(_art_panel(), unsafe_allow_javascript=True)
        with right:
            _form()
