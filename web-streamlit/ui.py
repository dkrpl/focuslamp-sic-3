"""Tema visual (hijau tosca) + komponen HTML untuk dashboard FocusLamp."""
from __future__ import annotations

import base64
import html
from functools import lru_cache
from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).resolve().parent / "assets"

TEAL = "#0F766E"
TEAL_DARK = "#0F3F38"
INK = "#0F172A"
MUTED = "#4B5563"

CLASS_META = {
    "OPTIMAL_FOCUS": {"title": "Fokus Optimal", "bg": "#E3F6EC", "fg": "#1E7A4C", "ring": "#FFFFFF", "glow": "rgba(52,211,153,0.55)", "dot": "#34D399", "bar": "#1E8E55"},
    "LOW_LIGHT_RISK": {"title": "Cahaya Kurang", "bg": "#FFF4DB", "fg": "#8A5A00", "ring": "#FFD278", "glow": "rgba(251,191,36,0.6)", "dot": "#FBBF24", "bar": "#C98A12"},
    "DISTRACTED": {"title": "Terganggu", "bg": "#FDE8E8", "fg": "#B42318", "ring": "#FFB000", "glow": "rgba(251,146,60,0.6)", "dot": "#FB923C", "bar": "#C2410C"},
    "AWAY": {"title": "Meninggalkan Meja", "bg": "#F3E5F5", "fg": "#7B1FA2", "ring": "#E5484D", "glow": "rgba(192,132,252,0.55)", "dot": "#C084FC", "bar": "#7B1FA2"},
}
CLASS_ORDER = ["OPTIMAL_FOCUS", "LOW_LIGHT_RISK", "DISTRACTED", "AWAY"]

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
/* Font hanya pada elemen teks (bukan ikon) supaya ikon Material tidak berubah jadi tulisan */
.stApp, .stApp p, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp button, .stApp input, .stApp textarea, .stApp table { font-family: 'Plus Jakarta Sans', system-ui, sans-serif; }
.stApp { background: #F5F8F7; }
html { scroll-behavior: smooth; }
.block-container { padding-top: 1.2rem; padding-bottom: 6rem; max-width: 1240px; }
h1, h2, h3 { letter-spacing: -0.02em; color: #0F172A; }
.stApp h5 { font-size: 17px; font-weight: 800; margin: 4px 0 2px; }

/* ---------- Sidebar putih bersih (seperti dashboard React tim) ---------- */
[data-testid="stSidebar"] { background: #FFFFFF; border-right: 1px solid #E5ECEA; }
[data-testid="stSidebarNavSeparator"] { display: none; }
[data-testid="stNavSectionHeader"] p, [data-testid="stNavSectionHeader"] span { font-size: 12px !important; font-weight: 800 !important;
  letter-spacing: 0.08em; text-transform: uppercase; color: #6B7280 !important; }
[data-testid="stSidebarNavLink"] { border-radius: 12px; padding: 9px 14px; margin: 3px 0; transition: background .2s ease, transform .2s ease; }
[data-testid="stSidebarNavLink"] p, [data-testid="stSidebarNavLink"] span { color: #4B5563; font-weight: 600; }
[data-testid="stSidebarNavLink"]:hover { background: #F0F6F4; transform: translateX(2px); }
[data-testid="stSidebarNavLink"][aria-current="page"] { background: linear-gradient(135deg, #0F766E, #0F3F38); box-shadow: 0 8px 18px rgba(15,63,56,0.22); }
[data-testid="stSidebarNavLink"][aria-current="page"] p, [data-testid="stSidebarNavLink"][aria-current="page"] span { color: #FFFFFF !important; font-weight: 800; }
.fl-side-user { display: flex; align-items: center; gap: 12px; padding: 12px; border-radius: 16px; border: 1px solid #E5ECEA; margin-top: 10px; }
.fl-side-user .av { width: 38px; height: 38px; border-radius: 50%; background: #E6F6F2; color: #0F4F47; display: flex; align-items: center;
  justify-content: center; font-weight: 800; flex: none; }
.fl-side-status { margin-top: 12px; padding: 12px 14px; border-radius: 16px; background: #F5F8F7; font-size: 12px; color: #374151;
  display: flex; flex-direction: column; gap: 8px; }

/* Elemen tak terlihat (CSS, skrip, tombol chat melayang) jangan memakan jarak antar-blok */
[data-testid="stElementContainer"]:has(> [data-testid="stHtml"] > script:only-child),
[data-testid="stElementContainer"]:has([data-testid="stMarkdownContainer"] > style:only-child),
[data-testid="stLayoutWrapper"]:has(> .st-key-fl_chat) { position: absolute !important; width: 0 !important; height: 0 !important; overflow: visible; }

/* ---------- Bar atas ---------- */
.st-key-fl_topbar { padding: 4px 0 14px; margin-bottom: 18px; border-bottom: 1px solid #E5ECEA; }
.fl-top-title { font-size: 15px; font-weight: 800; color: #0F172A; }
.st-key-fl_topbar [data-testid="stBaseButton-secondary"] { background: #E6F6F2; border: 1px solid #BFE6DC; }
.st-key-fl_topbar [data-testid="stBaseButton-secondary"] p { color: #0F4F47; font-weight: 700; }

/* ---------- Tombol & input ---------- */
.stApp button { transition: transform .15s ease, box-shadow .2s ease, background .2s ease; }
.stApp button:active { transform: scale(0.97); }
.stApp [data-testid="stBaseButton-primary"], .stApp [data-testid="stBaseButton-primaryFormSubmit"] {
  background: linear-gradient(135deg, #0F766E, #115E59); border: 0; border-radius: 999px; font-weight: 700;
  box-shadow: 0 8px 18px rgba(15,118,110,0.25); }
.stApp [data-testid="stBaseButton-primary"]:hover { box-shadow: 0 12px 24px rgba(15,118,110,0.32); transform: translateY(-1px); }
.stApp [data-testid="stBaseButton-secondary"], .stApp [data-testid="stBaseButton-secondaryFormSubmit"] { border-radius: 999px; }

[data-testid="stForm"] { border: 0; padding: 0; }
/* Kolom isian putih bergaris tipis (Streamlit 1.67 memakai react-aria) */
.stApp [data-testid="stTextInputRootElement"], .stApp [data-testid="stTextAreaRootElement"],
.stApp [data-testid="stNumberInputContainer"], .stApp [data-baseweb="select"] > div {
  background: #FFFFFF; border: 1px solid #D5DAE1; border-radius: 12px; }
.stApp [data-testid="stTextInputField"], .stApp [data-testid="stNumberInputField"], .stApp textarea { background: transparent; }
.stApp [data-testid="stSelectbox"] [role="group"] { background: #FFFFFF; border: 1px solid #D5DAE1; border-radius: 12px; }
.stApp [data-testid="stTextInputRootElement"]:focus-within, .stApp [data-testid="stNumberInputContainer"]:focus-within {
  border-color: #0F766E; box-shadow: 0 0 0 3px rgba(15,118,110,0.15); }

/* ---------- Kartu ---------- */
.fl-card, .fl-kpi, .stPlotlyChart, .st-key-fl_dev, .st-key-fl_habit, .st-key-fl_recent {
  background: #FFFFFF; border: 1px solid #E5ECEA; box-shadow: 0 1px 2px rgba(15,23,42,0.04); transition: transform .25s ease, box-shadow .25s ease; }
.fl-card { border-radius: 24px; padding: 22px 24px; }
.fl-kpi { border-radius: 18px; padding: 16px 18px; height: 100%; }
/* Tinggi wadah grafik dikunci Streamlit = tinggi figur, jadi jangan beri padding (bagian bawah akan terpotong) */
.stPlotlyChart { border-radius: 20px; padding: 0; overflow: hidden; }
.fl-card:hover, .fl-kpi:hover, .st-key-fl_dev:hover, .st-key-fl_habit:hover { transform: translateY(-2px); box-shadow: 0 14px 30px rgba(15,63,56,0.09); }
.fl-kpi .lbl { font-size: 12px; font-weight: 700; color: #4B5563; }
.fl-kpi .val { font-size: 26px; font-weight: 800; letter-spacing: -0.02em; color: #0F172A; line-height: 1.2; }
.fl-kpi .hint { font-size: 12px; color: #4B5563; }
.fl-bar { height: 10px; border-radius: 999px; background: #E7EEEC; overflow: hidden; }
.fl-bar > div { height: 100%; border-radius: 999px; transform-origin: left; }
.fl-chip { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; }
.fl-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.fl-lamp { background: radial-gradient(circle at 50% 45%, rgba(126,240,205,0.25) 0%, rgba(126,240,205,0) 55%), linear-gradient(160deg, #1F6F62 0%, #0F3F38 100%);
  color: #FFFFFF; border-radius: 24px; padding: 22px; display: flex; flex-direction: column; align-items: center; gap: 18px; }
.fl-ring-out { width: 210px; height: 210px; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: #10302B;
  animation: flPulse 3s ease-in-out infinite; }
.fl-ring-in { width: 170px; height: 170px; border-radius: 50%; box-sizing: border-box; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; }
/* Kotak info & peringatan, ikon digambar lewat SVG di latar (tanpa emoji) */
.fl-note, .fl-warn { padding: 12px 14px 12px 42px; border-radius: 14px; font-size: 14px; font-weight: 600;
  background-repeat: no-repeat; background-position: 14px 13px; background-size: 18px 18px; }
.fl-note { background-color: #E6F6F2; color: #0F4F47; background-image: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%230F766E" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 11v5.5"/><path d="M12 7.6v.01"/></svg>'); }
.fl-warn { background-color: #FFF4DB; color: #6B4600; background-image: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%238A5A00" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.5L2.5 20h19z"/><path d="M12 10v4.5"/><path d="M12 17.3v.01"/></svg>'); }

/* ---------- Live: kartu lampu gelap berisi tombol ---------- */
.st-key-fl_lampbox { border-radius: 26px; padding: 22px; color: #FFFFFF; gap: 18px;
  background: radial-gradient(circle at 50% 42%, rgba(126,240,205,0.28) 0%, rgba(126,240,205,0) 55%), linear-gradient(160deg, #1F6F62 0%, #0F3F38 100%); }
.st-key-fl_lampbox [data-testid="stBaseButton-primary"] { background: #5EEAD4; box-shadow: 0 8px 18px rgba(94,234,212,0.3); }
.st-key-fl_lampbox [data-testid="stBaseButton-primary"] p { color: #0F3F38 !important; font-weight: 800; }
.st-key-fl_lampbox [data-testid="stBaseButton-secondary"] { background: transparent; border: 1px solid rgba(255,255,255,0.35); }
.st-key-fl_lampbox [data-testid="stBaseButton-secondary"] p { color: #FFFFFF; font-weight: 700; }
.st-key-fl_lampbox [data-testid="stSelectbox"] [role="group"] { background: rgba(255,255,255,0.08) !important; border: 1px solid rgba(255,255,255,0.35) !important;
  border-radius: 999px !important; }
.st-key-fl_lampbox [data-testid="stSelectbox"] input { color: #FFFFFF !important; -webkit-text-fill-color: #FFFFFF; font-weight: 700; }
.st-key-fl_lampbox [data-testid="stSelectbox"] svg { fill: #FFFFFF; color: #FFFFFF; }
.st-key-fl_lampbox { min-height: 100%; justify-content: space-between; }
.st-key-fl_lampbox button:disabled { opacity: 0.45; }
.st-key-fl_chartbox, .st-key-fl_eventbox { background: #FFFFFF; border: 1px solid #E5ECEA; border-radius: 24px; padding: 20px 22px; height: 100%; }
.st-key-fl_chartbox .stPlotlyChart { border: 0; padding: 0; box-shadow: none; }
/* ---------- Rekam Dataset ---------- */
.st-key-fl_ds_calib, .st-key-fl_ds_rec, .st-key-fl_ds_data { background: #FFFFFF; border: 1px solid #E5ECEA; border-radius: 24px;
  padding: 20px 22px; gap: 12px; }
.st-key-fl_ds_calib { height: 100%; }

/* ---------- Beranda ---------- */
.fl-date { font-size: 12px; font-weight: 800; letter-spacing: 0.1em; color: #4B5563; text-transform: uppercase; }
.fl-hello { margin: 2px 0 10px !important; padding: 0 !important; font-size: clamp(26px, 1.6vw + 14px, 34px) !important; font-weight: 800 !important;
  line-height: 1.15 !important; }
.st-key-fl_hero { border-radius: 26px; padding: 26px 28px; color: #FFFFFF; box-shadow: 0 18px 40px rgba(15,63,56,0.25);
  background: radial-gradient(circle at 85% 0%, rgba(126,240,205,0.35) 0%, rgba(126,240,205,0) 45%), linear-gradient(150deg, #2B9A82 0%, #1F6F62 45%, #0F3F38 100%); }
.st-key-fl_hero p, .st-key-fl_hero span, .st-key-fl_hero b { color: #FFFFFF; }
.st-key-fl_hero [data-testid="stBaseButton-secondary"] { background: #FFFFFF; border: 0; }
.st-key-fl_hero [data-testid="stBaseButton-secondary"] p, .st-key-fl_hero [data-testid="stBaseButton-secondary"] span { color: #0F3F38 !important; font-weight: 800; }
.fl-hero-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(84px, 100%), 1fr)); gap: 12px; margin-top: 18px; }
.fl-hero-tiles div { background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.14); border-radius: 18px; padding: 14px 16px; }
.fl-hero-tiles small { display: block; font-size: 13px; color: #D7F3EA; }
.fl-hero-tiles b { font-size: clamp(22px, 1.4vw + 12px, 30px); font-weight: 800; letter-spacing: -0.02em; white-space: nowrap; }
.st-key-fl_dev, .st-key-fl_habit, .st-key-fl_recent { border-radius: 26px; padding: 22px 24px; }
.st-key-fl_insight { border-radius: 26px; padding: 22px 24px; background: #EAF6F2; border: 1px solid #CDE9E1; }
.fl-card-title { display: flex; align-items: center; gap: 10px; font-size: clamp(17px, 0.4vw + 14px, 19px); font-weight: 800; color: #0F172A; min-width: 0; }
.fl-card-title i { width: 34px; height: 34px; border-radius: 10px; background: #E6F6F2; color: #0F766E; display: inline-flex; align-items: center;
  justify-content: center; font-style: normal; flex: none; }
.fl-mini-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(84px, 100%), 1fr)); gap: 10px; margin-top: 14px; }
.fl-mini { background: #F5F8F7; border-radius: 16px; padding: 12px 14px; }
.fl-mini small { display: block; font-size: 13px; color: #4B5563; }
.fl-mini b { font-size: clamp(20px, 1vw + 12px, 26px); font-weight: 800; color: #0F172A; white-space: nowrap; }
.fl-act { display: flex; justify-content: space-between; align-items: center; gap: 8px 12px; padding: 12px 0; border-top: 1px solid #EEF2F1; font-size: 14px;
  flex-wrap: wrap; }

/* ---------- Tombol Tanya AI melayang (pojok kanan bawah) ---------- */
.st-key-fl_chat { position: fixed; right: 24px; bottom: 24px; z-index: 999990; width: auto !important; }
.st-key-fl_chat button { height: 56px; padding: 0 22px; border-radius: 999px; border: 0;
  background: linear-gradient(135deg, #0F766E, #0F3F38) !important; box-shadow: 0 10px 28px rgba(15,63,56,0.35); animation: flFloat 3.6s ease-in-out infinite; }
.st-key-fl_chat button p { color: #FFFFFF !important; font-weight: 800; font-size: 15px; }
[data-testid="stPopoverBody"] { width: min(400px, calc(100vw - 32px)); max-height: min(620px, calc(100vh - 120px)); border-radius: 20px;
  translate: 0 -10px; animation: flPop .28s cubic-bezier(.2,.8,.2,1) both; }
/* Layar pendek (HP): kotak riwayat chat mengecil supaya panel tidak menabrak tombol & tidak terpotong */
div:has(> .st-key-fl_chatbox) { height: clamp(130px, calc(70vh - 315px), 320px) !important; flex: 0 0 clamp(130px, calc(70vh - 315px), 320px) !important; }
.st-key-fl_chatbox { height: 100% !important; }

/* ---------- Animasi halus (dimatikan bila pengguna memilih "kurangi gerakan") ---------- */
@keyframes flUp { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: none; } }
@keyframes flGrow { from { transform: scaleX(0); } to { transform: scaleX(1); } }
@keyframes flPulse { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.03); } }
@keyframes flFloat { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-3px); } }
/* Panel Tanya AI: JANGAN pakai transform di sini, karena Streamlit memosisikan panel lewat transform
   (kalau ditimpa, panel loncat ke pojok kiri atas). Pakai translate/scale terpisah. */
@keyframes flPop { from { opacity: 0; translate: 0 0; scale: 0.98; } to { opacity: 1; translate: 0 -10px; scale: 1; } }
/* Muncul berurutan: setiap blok di halaman naik pelan satu per satu */
.fl-anim { animation: flUp .6s cubic-bezier(.2,.7,.2,1) both; animation-delay: calc(var(--i, 0) * 70ms); }
.fl-anim .fl-bar > div { animation: flGrow 1.1s cubic-bezier(.2,.7,.2,1) both; animation-delay: calc(var(--i, 0) * 70ms + 200ms); }
.st-key-fl_hero, .st-key-fl_dev, .st-key-fl_habit, .st-key-fl_insight, .st-key-fl_recent, .stPlotlyChart, [data-testid="stDataFrame"] {
  animation: flUp .6s cubic-bezier(.2,.7,.2,1) both; }
.st-key-fl_dev { animation-delay: 80ms; } .st-key-fl_habit { animation-delay: 160ms; } .st-key-fl_insight { animation-delay: 240ms; }
.st-key-fl_recent { animation-delay: 320ms; }
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; scroll-behavior: auto !important; }
}
.stApp [data-testid="stHeaderActionElements"] { display: none; }
.fl-ring-in span:first-child { max-width: 82%; text-align: center; line-height: 1.2; }
@media (max-width: 640px) {
  .st-key-fl_lampbox [data-testid="stHorizontalBlock"] { flex-direction: row !important; flex-wrap: nowrap !important; gap: 8px !important; }
  .st-key-fl_lampbox [data-testid="stColumn"] { width: auto !important; flex: 1 1 0 !important; min-width: 0 !important; }
  .st-key-fl_topbar { display: none; }
  .fl-hero-tiles small { font-size: 12px; } .fl-hero-tiles div { padding: 10px 12px; }
  .fl-mini { padding: 10px 12px; } .fl-mini small { font-size: 12px; } .fl-mini b { font-size: 19px; }
  .fl-hero-tiles { gap: 8px; } .fl-hero-tiles b { font-size: 22px; } .fl-hello { font-size: 26px !important; }
  .st-key-fl_hero, .st-key-fl_dev, .st-key-fl_habit, .st-key-fl_insight, .st-key-fl_recent { padding: 18px; border-radius: 22px; }
}

/* ---------- Ikon, judul, deret angka ---------- */
.fl-svg { display: inline-block; vertical-align: middle; flex: none; }
.fl-sec { display: flex; align-items: center; gap: 8px; font-size: 17px; font-weight: 800; color: #0F172A; margin: 6px 0 2px; }
.fl-sec .fl-svg { color: #0F766E; }
.fl-page-h1 { margin: 0 !important; padding: 0 !important; font-size: clamp(22px, 1.2vw + 14px, 28px) !important; font-weight: 800 !important;
  line-height: 1.2 !important; }
.fl-kpis-wrap { container-type: inline-size; }
.fl-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(170px, 100%), 1fr)); gap: 12px; }
.fl-kpis.n4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.fl-kpis.n5 { grid-template-columns: repeat(5, minmax(0, 1fr)); }
@container (max-width: 900px) { .fl-kpis.n5 { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@container (max-width: 760px) { .fl-kpis.n4 { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@container (max-width: 560px) { .fl-kpis.n5 { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@container (max-width: 330px) { .fl-kpis.n4, .fl-kpis.n5 { grid-template-columns: minmax(0, 1fr); } }
.fl-ok { display: inline-flex; align-items: center; gap: 4px; }
.fl-wm { display: flex; gap: 10px; align-items: flex-start; }
.fl-wm .fl-svg { margin-top: 1px; }
.fl-live-src { font-size: 12px; font-weight: 700; color: #4B5563; margin-bottom: 4px; }
[data-testid="stButtonGroup"] > div { flex-wrap: wrap; }

/* ---------- Tata letak responsif ----------
   Kolom Streamlit baru menumpuk di bawah 640px. Di laptop kecil / tablet (sidebar terbuka) kolom jadi sempit sekali,
   jadi kolom dibuat otomatis turun baris bila lebarnya kurang dari ±300px. */
.block-container [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
.block-container [data-testid="stColumn"] { min-width: min(100%, 300px); }
.block-container [data-testid="stColumn"] [data-testid="stColumn"],
.block-container [data-testid="stForm"] [data-testid="stColumn"],
.block-container [data-testid="stExpander"] [data-testid="stColumn"],
.st-key-fl_recent [data-testid="stColumn"], .st-key-fl_home_head [data-testid="stColumn"] { min-width: min(100%, 170px); }
.block-container .st-key-fl_lampbox [data-testid="stColumn"] { min-width: 0; }
@media (min-width: 641px) {  /* di HP biarkan Streamlit menumpuk kolom login (panel karakter di atas, form di bawah) */
  .block-container .st-key-fl_login [data-testid="stColumn"] { min-width: 0; }
}
.st-key-fl_recent [data-testid="stPageLink"] { display: flex; justify-content: flex-end; }
.st-key-fl_lampbox [data-testid="stHorizontalBlock"], .st-key-fl_topbar { flex-wrap: nowrap; }
.st-key-fl_topbar > div:first-child { min-width: 0; }
.fl-top-title { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
[data-testid="stDataFrame"] { max-width: 100%; }
@media (max-width: 1100px) {
  .block-container { padding-left: 1.4rem; padding-right: 1.4rem; }
  .fl-card, .st-key-fl_dev, .st-key-fl_habit, .st-key-fl_recent, .st-key-fl_insight { padding: 18px 20px; }
  .st-key-fl_chartbox, .st-key-fl_eventbox, .st-key-fl_ds_calib, .st-key-fl_ds_rec, .st-key-fl_ds_data { padding: 18px; }
}
@media (max-width: 640px) {
  .fl-kpis { gap: 10px; }
  .fl-kpi { padding: 14px; } .fl-kpi .val { font-size: 21px; }
  .st-key-fl_chat button { height: 50px; padding: 0 18px; }
  .st-key-fl_lampbox { padding: 18px; }
}

/* ================= Halaman login ================= */
.stApp:has(.st-key-fl_login) [data-testid="stHeader"],
.stApp:has(.st-key-fl_login) [data-testid="stSidebar"],
.stApp:has(.st-key-fl_login) [data-testid="stSidebarCollapsedControl"],
.stApp:has(.st-key-fl_login) [data-testid="collapsedControl"] { display: none !important; }
.st-key-fl_login { background: #FFFFFF; border-radius: 32px; padding: 14px 44px 22px 14px; box-shadow: 0 24px 60px rgba(15,63,56,0.14); }
.fl-login-art { position: relative; overflow: hidden; color: #FFFFFF; border-radius: 26px; min-height: min(660px, calc(100vh - 110px));
  background: radial-gradient(circle at 55% 52%, rgba(126,240,205,0.38) 0%, rgba(126,240,205,0) 45%), linear-gradient(160deg, #3AA58C 0%, #1F6F62 55%, #0F3F38 100%);
  clip-path: polygon(0 0, 100% 0, 93% 100%, 0 100%); font-family: 'Plus Jakarta Sans', system-ui, sans-serif; }
/* st.html membuang SVG, jadi hiasan lingkaran & ikon dibuat dengan CSS */
.fl-ring1, .fl-ring2 { position: absolute; left: 50%; top: 44%; border-radius: 50%; transform: translate(-50%, -50%) rotate(-30deg); }
.fl-ring1 { width: 540px; height: 540px; border: 3px solid rgba(239,255,250,0.22); border-right-color: transparent; border-bottom-color: transparent; }
.fl-ring2 { width: 440px; height: 440px; border: 5px solid rgba(239,255,250,0.4); border-left-color: transparent; border-top-color: transparent; }
.fl-login-art .ico i { width: 18px; height: 18px; border-radius: 50%; border: 3px solid #0F766E; display: flex; align-items: center; justify-content: center; }
.fl-login-art .ico i::after { content: ""; width: 6px; height: 6px; border-radius: 50%; background: #0F766E; }
.st-key-fl_login input::placeholder { color: #9CA3AF; font-weight: 500; }
.fl-scrim-b { position: absolute; inset: auto 0 0 0; height: 170px; background: linear-gradient(0deg, rgba(8,36,32,0.65), rgba(8,36,32,0)); }
.fl-scrim-t { position: absolute; inset: 0 0 auto 0; height: 110px; background: linear-gradient(180deg, rgba(8,36,32,0.5), rgba(8,36,32,0)); }
.fl-login-art .top { position: absolute; top: 22px; left: 26px; right: 60px; z-index: 2; display: flex; align-items: center; justify-content: space-between;
  font-weight: 800; font-size: 16px; }
.fl-login-art .lang { padding: 6px 14px; border: 1.5px solid rgba(255,255,255,0.75); border-radius: 999px; font-size: 13px; font-weight: 700; }
.fl-login-art .ped { position: absolute; left: 50%; bottom: 96px; transform: translateX(-50%); width: 80%; max-width: 440px; height: 62px; border-radius: 50%;
  background: #1E2B2A; box-shadow: 0 0 0 4px rgba(94,234,212,0.45), 0 0 36px 8px rgba(94,234,212,0.45); }
.fl-login-art img { position: absolute; left: 50%; bottom: 116px; transform: translateX(-50%); height: min(450px, calc(100vh - 330px));
  width: auto; max-width: 92%; object-fit: contain; object-position: center bottom; filter: drop-shadow(0 16px 22px rgba(4,20,18,0.45)); }
.fl-login-art .cap { position: absolute; left: 20px; right: 56px; bottom: 22px; z-index: 2; display: flex; align-items: center; gap: 10px; }
.fl-login-art .capcard { flex: 1; min-width: 0; display: flex; align-items: center; gap: 12px; padding: 7px 16px 7px 7px; border-radius: 999px;
  background: rgba(8,36,32,0.45); border: 1px solid rgba(255,255,255,0.28); backdrop-filter: blur(8px); border-radius: 26px; }
.fl-login-art .ico { width: 42px; height: 42px; border-radius: 50%; background: #F4FFFB; display: flex; align-items: center; justify-content: center; flex: none; }
.fl-login-art .txt { display: flex; flex-direction: column; min-width: 0; line-height: 1.3; }
.fl-login-art .txt b { display: flex; align-items: center; gap: 8px; font-size: 16px; }
.fl-login-art .txt small { font-size: 13px; color: #E0F5EF; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.fl-login-art .arw { width: 44px; height: 44px; flex: none; border-radius: 50%; border: 1.5px solid rgba(255,255,255,0.8); background: transparent;
  color: #FFFFFF; display: flex; align-items: center; justify-content: center; cursor: pointer; padding: 0; }
/* Panah dibuat dari garis CSS (st.html membuang SVG) */
.fl-login-art .arw::before { content: ""; width: 9px; height: 9px; border-top: 2.2px solid currentColor; border-right: 2.2px solid currentColor;
  transform: translateX(-2px) rotate(45deg); }
.fl-login-art .arw.prev::before { transform: translateX(2px) rotate(-135deg); }
.fl-login-art .arw:hover { background: rgba(255,255,255,0.12); }
.fl-brand { display: flex; align-items: center; justify-content: center; gap: 10px; font-size: 22px; font-weight: 800; letter-spacing: -0.02em; color: #0F172A; }
.fl-login-h1 { margin: 14px 0 4px !important; padding: 0 !important; text-align: center; font-size: clamp(28px, 2.4vw + 6px, 38px) !important; font-weight: 800 !important;
  line-height: 1.12 !important; text-wrap: balance; }
.fl-login-sub { margin: 0 0 6px; text-align: center; color: #374151; font-size: 15px; }
.fl-forgot { text-align: right; font-size: 13px; color: #374151; margin-top: -4px; }
.fl-forgot b { color: #0F766E; text-decoration: underline; }
.fl-switch-q { font-size: 15px; color: #374151; }
.st-key-auth_switch button { padding: 0 2px; min-height: 0; }
.st-key-auth_switch button p { color: #0F766E; font-weight: 800; font-size: 15px; }
.st-key-fl_switch_row { gap: 6px; }
.fl-server { display: flex; justify-content: center; align-items: center; gap: 8px; font-size: 12px; font-weight: 700; color: #0F4F47; }
.fl-login-foot { display: flex; flex-direction: column; align-items: center; gap: 12px; margin-top: 10px; }
.fl-login-foot span { font-size: 12px; color: #4B5563; text-align: center; }
.fl-icos { display: flex; gap: 14px; }
.fl-ico { width: 44px; height: 44px; border-radius: 50%; background: #EEF3F2; color: #1F2937 !important; display: flex; align-items: center; justify-content: center; }
/* Label di dalam kolom isian (seperti desain) */
.st-key-fl_login [data-testid="stTextInput"] { position: relative; }
.st-key-fl_login [data-testid="stTextInput"] [data-testid="stWidgetLabel"] { position: absolute; top: 7px; left: 15px; z-index: 2; min-height: 0; margin: 0; pointer-events: none; }
.st-key-fl_login [data-testid="stTextInput"] [data-testid="stWidgetLabel"] p { font-size: 12px; color: #4B5563; }
.st-key-fl_login [data-testid="stTextInputRootElement"] { height: 58px; align-items: flex-end; }
.st-key-fl_login [data-testid="stTextInputField"] { padding-top: 22px; padding-bottom: 8px; font-weight: 600; font-size: 15px; }
.st-key-fl_login [data-testid="stFormSubmitButton"] button { height: 52px; }
.st-key-fl_login [data-testid="stFormSubmitButton"] button p { font-size: 16px; font-weight: 700; }

/* Login di laptop kecil / tablet (641-1100px): panel karakter tetap di kiri tapi lebih ringkas */
@media (min-width: 641px) and (max-width: 1100px) {
  .block-container:has(.st-key-fl_login) { max-width: 980px; padding-left: 1rem; padding-right: 1rem; }
  .st-key-fl_login { padding: 12px 26px 18px 12px; border-radius: 28px; }
  .st-key-fl_login > div > [data-testid="stHorizontalBlock"] { gap: 1.4rem; }
  .fl-login-art { clip-path: polygon(0 0, 100% 0, 95% 100%, 0 100%); }
  .fl-login-art .top { left: 20px; right: 34px; font-size: 14px; }
  .fl-login-art .cap { left: 14px; right: 30px; bottom: 16px; }
  .fl-login-art .arw, .fl-login-art .ico { display: none; }
  .fl-login-art .capcard { padding: 10px 14px; border-radius: 18px; }
  .fl-login-art .txt b { font-size: 15px; }
  .fl-login-art .txt small { white-space: normal; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; font-size: 12.5px; }
  .fl-login-art img { bottom: 108px; max-width: 94%; }
  .fl-login-art .ped { width: 86%; bottom: 92px; height: 54px; }
  .fl-ring1 { width: 440px; height: 440px; } .fl-ring2 { width: 360px; height: 360px; }
  .fl-login-sub { font-size: 14px; }
}
@media (max-width: 900px) {
  .block-container { padding-left: 0.9rem; padding-right: 0.9rem; padding-top: 3.6rem; }
  .st-key-fl_chat { right: 14px; bottom: 14px; }
  .fl-ring-out { width: 180px; height: 180px; } .fl-ring-in { width: 146px; height: 146px; }
}
@media (max-width: 640px) {
  /* Login di HP: muat SATU layar tanpa scroll. Tinggi form ~ --fl-form, sisanya untuk panel karakter */
  .stApp:has(.st-key-fl_login) { --fl-form: 418px; }
  .block-container:has(.st-key-fl_login) { padding: 0 !important; max-width: 100% !important; }
  .st-key-fl_login { padding: 0; border-radius: 0; box-shadow: none; background: transparent; margin-top: -1rem; gap: 0; }
  .st-key-fl_login [data-testid="stHorizontalBlock"] { gap: 0; }
  .fl-login-art { border-radius: 0; clip-path: none; min-height: 0; height: max(250px, calc(100svh - var(--fl-form))); }
  .fl-ring1 { width: 460px; height: 460px; top: 42%; } .fl-ring2 { width: 370px; height: 370px; top: 42%; }
  .fl-login-art .top { left: 18px; right: 18px; top: 18px; font-size: 15px; }
  .fl-login-art .lang { padding: 4px 12px; }
  .fl-login-art img { height: max(130px, calc(100svh - var(--fl-form) - 150px)); bottom: 104px; }
  .fl-login-art .ped { bottom: 90px; width: 84%; height: 50px; }
  .fl-login-art .cap { left: 14px; right: 14px; bottom: 44px; }
  .fl-login-art .capcard { padding: 5px 14px 5px 5px; gap: 10px; }
  .fl-login-art .ico { width: 36px; height: 36px; }
  .fl-login-art .txt b { font-size: 15px; } .fl-login-art .txt small { font-size: 12px; }
  .fl-login-art .arw { width: 40px; height: 40px; font-size: 18px; }
  .st-key-fl_login [data-testid="stColumn"]:last-child { background: #FFFFFF; border-radius: 28px 28px 0 0; margin-top: -30px; position: relative;
    z-index: 3; padding: 16px 20px 10px; min-height: calc(var(--fl-form) + 30px); box-sizing: border-box; }
  .st-key-fl_login [data-testid="stColumn"]:last-child [data-testid="stVerticalBlock"] { gap: 0.5rem; }
  .fl-brand { font-size: 19px; gap: 8px; } .fl-brand svg { width: 24px; height: 28px; }
  .fl-login-h1 { font-size: 27px !important; margin: 4px 0 0 !important; }
  .fl-login-sub { font-size: 13.5px; margin: 0 0 10px !important; }
  .st-key-fl_login .stMarkdown:has(.fl-login-h1) { margin-bottom: 4px; }
  .st-key-fl_login [data-testid="stTextInputRootElement"] { height: 52px; }
  .st-key-fl_login [data-testid="stTextInput"] [data-testid="stWidgetLabel"] { top: 5px; }
  .st-key-fl_login [data-testid="stTextInputField"] { padding-top: 18px; padding-bottom: 6px; }
  .fl-forgot { font-size: 12px; margin-top: -6px; }
  .st-key-fl_login [data-testid="stFormSubmitButton"] button { height: 48px; }
  .fl-switch-q, .st-key-auth_switch button p { font-size: 14px !important; }
  .fl-server { font-size: 11px; margin: 2px 0 6px; }
  .fl-login-foot { gap: 8px; margin-top: 0; }
  .fl-ico { width: 38px; height: 38px; } .fl-ico svg { width: 17px; height: 17px; }
  .fl-login-foot span { font-size: 11px; }
}
@media (max-width: 640px) {
  /* Mode Daftar: kolom lebih banyak -> panel karakter mengecil; nama depan & belakang tetap berdampingan */
  .stApp:has(.fl-reg-mark) { --fl-form: 560px; }
  .st-key-fl_login [data-testid="stForm"] [data-testid="stHorizontalBlock"] { flex-direction: row !important; flex-wrap: nowrap !important; gap: 10px !important; }
  .st-key-fl_login [data-testid="stForm"] [data-testid="stColumn"] { width: auto !important; flex: 1 1 0 !important; min-width: 0 !important;
    margin-top: 0 !important; min-height: 0 !important; padding: 0 !important; background: transparent !important; border-radius: 0 !important; }
  .stApp:has(.fl-reg-mark) .fl-icos, .stApp:has(.fl-reg-mark) .fl-server { display: none; }
}
/* HP pendek (mis. 667px): sembunyikan ikon tautan & status server supaya tetap tanpa scroll */
@media (max-width: 640px) and (max-height: 760px) {
  .stApp:has(.st-key-fl_login) { --fl-form: 360px; }
  .fl-icos, .fl-server { display: none; }
}
</style>
"""


# Ikon garis sederhana (SVG, 24x24) pengganti emoji. Warna mengikuti teks (currentColor).
ICONS = {
    "timer": '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2.5"/><path d="M9.5 2h5"/>',
    "bulb": '<path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 0-3.6 10.8c.6.5 1 1.2 1 2v.2h5.2v-.2c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z"/>',
    "sparkles": '<path d="M11 3l1.9 4.6L17.5 9.5l-4.6 1.9L11 16l-1.9-4.6L4.5 9.5l4.6-1.9z"/><path d="M18.5 14.5l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>',
    "trend": '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
    "history": '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1"/><path d="M3 4v5h5"/><path d="M12 7.5V12l3 2"/>',
    "ruler": '<rect x="2" y="7" width="20" height="10" rx="2"/><path d="M6 7v4M10 7v3M14 7v4M18 7v3"/>',
    "record": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3.5" fill="currentColor" stroke="none"/>',
    "database": '<ellipse cx="12" cy="5.5" rx="8" ry="3"/><path d="M4 5.5v13c0 1.7 3.6 3 8 3s8-1.3 8-3v-13"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "alert": '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5"/><path d="M12 16.5v.01"/>',
    "chart": '<path d="M3 3v18h18"/><path d="M7 15l4-5 3 3 5-6"/>',
    "bell": '<path d="M6 9a6 6 0 0 1 12 0c0 6.5 2.5 8 2.5 8h-17S6 15.5 6 9"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
    "grid": '<rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/>'
            '<rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/>',
    "bars": '<path d="M5 20v-8M11 20V5M17 20v-11M3 20.5h18"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "phone": '<rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M11 18h2"/>',
    "award": '<circle cx="12" cy="9" r="6"/><path d="M8.6 14.2L7 22l5-3 5 3-1.6-7.8"/>',
    "calendar": '<rect x="3" y="4.5" width="18" height="16.5" rx="2"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/>',
    "lock": '<rect x="4.5" y="10.5" width="15" height="10.5" rx="2"/><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5"/>',
}


def icon(name: str, size: int = 20, color: str = "currentColor", stroke: float = 2.0) -> str:
    """SVG ikon garis. Dipakai di st.markdown (st.html membuang SVG, jadi jangan dipakai di sana)."""
    return (f'<svg class="fl-svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def card_title(text: str, icon_name: str | None = None, extra_style: str = "") -> str:
    """Judul kartu: kotak ikon kecil + teks."""
    ico = f"<i>{icon(icon_name, 19)}</i>" if icon_name else ""
    style = f' style="{extra_style}"' if extra_style else ""
    return f'<div class="fl-card-title"{style}>{ico}<span>{esc(text)}</span></div>'


def section(text: str, icon_name: str) -> None:
    """Judul bagian di dalam halaman (pengganti '##### judul')."""
    st.markdown(f'<div class="fl-sec">{icon(icon_name, 18)}<span>{esc(text)}</span></div>', unsafe_allow_html=True)


def apply_theme() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


@lru_cache(maxsize=4)
def asset_data_uri(name: str) -> str:
    p = ASSETS / name
    if not p.exists():
        return ""
    mime = {"webp": "image/webp", "png": "image/png", "svg": "image/svg+xml"}[p.suffix.lstrip(".")]
    return f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}"


def esc(v) -> str:
    return html.escape("" if v is None else str(v))


def meta(label: str | None) -> dict:
    return CLASS_META.get(label or "", {"title": "Belum ada prediksi", "bg": "#EEF2F1", "fg": "#4B5563", "ring": "#9CA3AF",
                                         "glow": "rgba(148,163,184,0.25)", "dot": "#9CA3AF", "bar": "#9CA3AF"})


def page_header(title: str, subtitle: str = "", chip: str = "") -> None:
    chip_html = f'<span class="fl-chip" style="background:#E6F6F2;color:#0F4F47">{esc(chip)}</span>' if chip else ""
    st.markdown(
        f'<div style="display:flex;flex-direction:column;gap:4px;margin-bottom:6px">'
        f'<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">'
        f'<h1 class="fl-page-h1">{esc(title)}</h1>{chip_html}</div>'
        f'<p style="margin:0;font-size:14px;color:{MUTED}">{esc(subtitle)}</p></div>',
        unsafe_allow_html=True,
    )


def kpi(label: str, value: str, hint: str = "", progress: float | None = None) -> str:
    bar = ""
    if progress is not None:
        pct = max(0.0, min(100.0, progress))
        bar = f'<div class="fl-bar" style="margin-top:8px"><div style="width:{pct:.0f}%;background:{TEAL}"></div></div>'
    long = ' style="font-size:clamp(18px,1vw + 12px,22px)"' if len(str(value)) > 11 else ""
    return (f'<div class="fl-kpi"><div class="lbl">{esc(label)}</div><div class="val"{long}>{esc(value)}</div>'
            f'<div class="hint">{esc(hint)}</div>{bar}</div>')


def kpi_row(items: list[str], start: int = 0) -> None:
    """Deret kartu angka (grid yang otomatis turun baris di layar sempit); muncul berurutan dan angkanya menghitung naik."""
    cells = "".join(
        h.replace('class="fl-kpi"', f'class="fl-kpi fl-anim" style="--i:{start + n}"', 1).replace('<div class="val">', '<div class="val" data-count>', 1)
        for n, h in enumerate(items))
    st.markdown(kpi_grid(cells, len(items)), unsafe_allow_html=True)


def kpi_grid(cells_html: str, n: int) -> str:
    """Grid kartu yang jumlah kolomnya menyesuaikan lebar area (4 -> 2 -> 1, 5 -> 3 -> 2)."""
    return f'<div class="fl-kpis-wrap"><div class="fl-kpis n{n}">{cells_html}</div></div>'


def anim(html_str: str, i: int = 0) -> str:
    """Bungkus potongan HTML agar muncul halus (fade + naik) dengan jeda urutan i."""
    return f'<div class="fl-anim" style="--i:{i}">{html_str}</div>'


COUNTER_JS = r"""
<script>
(function () {
  if (window.__flCounter) return;
  window.__flCounter = true;
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const ease = t => 1 - Math.pow(1 - t, 3);
  function count(el) {
    el.dataset.counted = '1';
    if (reduce) return;
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      const m = node.nodeValue.match(/\d+(?:[.,]\d+)?/);
      if (!m) continue;
      const raw = m[0], sep = raw.includes(',') ? ',' : '.';
      const dec = raw.includes(sep) && /[.,]\d+$/.test(raw) && raw.split(sep)[1].length <= 2 ? raw.split(sep)[1].length : 0;
      const target = parseFloat(raw.replace(',', '.'));
      if (!isFinite(target) || target === 0) return;
      const before = node.nodeValue.slice(0, m.index), after = node.nodeValue.slice(m.index + raw.length);
      const t0 = performance.now(), dur = 900;
      const tick = now => {
        const p = Math.min(1, (now - t0) / dur);
        const v = (target * ease(p)).toFixed(dec).replace('.', sep);
        node.nodeValue = before + (p < 1 ? v : raw) + after;
        if (p < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
      return;
    }
  }
  const scan = () => document.querySelectorAll('[data-count]:not([data-counted])').forEach(count);
  new MutationObserver(scan).observe(document.body, { childList: true, subtree: true });
  scan();
})();
</script>
"""


def lamp_card(label: str | None, oled: str, timer: str, sub: str, state_label: str, animate: bool = False) -> str:
    m = meta(label)
    return (
        f'<div class="fl-lamp{" fl-anim" if animate else ""}" style="--i:0"><div style="align-self:stretch;display:flex;justify-content:space-between;align-items:center">'
        f'<span style="font-size:12px;font-weight:800;letter-spacing:0.08em;color:#BFE9DE">LAMPU</span>'
        f'<span class="fl-chip" style="background:rgba(255,255,255,0.12);color:#FDE68A">{esc(state_label)}</span></div>'
        f'<div class="fl-ring-out" style="box-shadow:0 0 70px 12px {m["glow"]}">'
        f'<div class="fl-ring-in" style="border:15px solid {m["ring"]};box-shadow:inset 0 0 26px {m["glow"]}">'
        f'<span style="font-size:11px;font-weight:800;letter-spacing:0.1em;color:#D7F3EA">{esc(oled)}</span>'
        f'<span style="font-size:36px;font-weight:800;font-variant-numeric:tabular-nums">{esc(timer)}</span>'
        f'<span style="font-size:11px;color:#BFE9DE">{esc(sub)}</span></div></div></div>'
    )


def lamp_ring(label: str | None, oled: str, timer: str, sub: str, state_label: str, code: str, animate: bool = False) -> str:
    m = meta(label)
    return (
        f'<div class="{"fl-anim" if animate else ""}" style="display:flex;flex-direction:column;align-items:center;gap:18px">'
        f'<div style="align-self:stretch;display:flex;justify-content:space-between;align-items:center">'
        f'<span style="font-size:12px;font-weight:800;letter-spacing:0.1em;color:#BFE9DE">LAMPU {esc(code).upper()}</span>'
        f'<span class="fl-chip" style="background:#5EEAD4;color:#0F3F38">{esc(state_label)}</span></div>'
        f'<div class="fl-ring-out" style="box-shadow:0 0 70px 14px {m["glow"]}">'
        f'<div class="fl-ring-in" style="border:15px solid {m["ring"]};box-shadow:inset 0 0 26px {m["glow"]}">'
        f'<span style="font-size:11px;font-weight:800;letter-spacing:0.1em;color:#D7F3EA">{esc(oled)}</span>'
        f'<span style="font-size:38px;font-weight:800;font-variant-numeric:tabular-nums;color:#FFFFFF">{esc(timer)}</span>'
        f'<span style="font-size:11px;color:#BFE9DE">{esc(sub)}</span></div></div></div>'
    )


def prediction_card(pred: dict | None, animate: bool = False) -> str:
    if not pred:
        return ('<div class="fl-card"><div style="font-size:13px;font-weight:700;color:#4B5563">PREDIKSI MODEL ML</div>'
                '<p style="margin:10px 0 0;font-size:15px">Belum ada data. Nyalakan lampu, atau pakai <b>Mode Simulasi</b>.</p></div>')
    label = pred.get("label")
    m = meta(label)
    conf = float(pred.get("confidence") or 0) * 100
    probs = pred.get("probabilities") or {}
    rows = ""
    for k in CLASS_ORDER:
        p = float(probs.get(k, 0)) * 100 if probs else (conf if k == label else 0)
        rows += (f'<div style="display:grid;grid-template-columns:minmax(92px,140px) minmax(0,1fr) 44px;gap:10px;align-items:center;font-size:13px">'
                 f'<span style="font-weight:600">{CLASS_META[k]["title"]}</span>'
                 f'<div class="fl-bar"><div style="width:{p:.0f}%;background:{CLASS_META[k]["bar"]}"></div></div>'
                 f'<span style="text-align:right;font-weight:700">{p:.0f}%</span></div>')
    act = pred.get("actuator") or {}
    src = {"edge_impulse": "Edge Impulse di ESP32", "mqtt_live": "model di server", "simulation": "Mode Simulasi"}.get(pred.get("source"), pred.get("source") or "-")
    tiles = "".join(
        f'<div style="padding:10px 12px;border-radius:14px;background:#F3F8F6"><div style="font-size:11px;font-weight:700;color:#4B5563">{t}</div>'
        f'<div style="font-size:13px;font-weight:600">{esc(v)}</div></div>'
        for t, v in (("Lampu", act.get("lamp_action", "-")), ("Layar OLED", act.get("oled_text", "-")), ("Buzzer", act.get("buzzer_action", "-")))
    )
    return (
        f'<div class="fl-card{" fl-anim" if animate else ""}" style="display:flex;flex-direction:column;gap:16px;--i:1">'
        f'<div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start">'
        f'<div style="display:flex;flex-direction:column;gap:8px;min-width:0"><span style="font-size:12px;font-weight:700;color:#4B5563;letter-spacing:0.04em">PREDIKSI MODEL ML</span>'
        f'<span style="align-self:flex-start;padding:7px 14px;border-radius:999px;font-size:19px;font-weight:800;background:{m["bg"]};color:{m["fg"]}">{m["title"]}</span>'
        f'<span style="font-size:13px;color:#4B5563">Kelas <b style="color:#0F172A">{esc(label)}</b> · {esc(" · ".join(x for x in (pred.get("model_name"), src) if x))}</span></div>'
        f'<div style="text-align:right"><div style="font-size:clamp(34px,4vw,44px);font-weight:800;line-height:1;letter-spacing:-0.03em">{conf:.0f}%</div>'
        f'<div style="font-size:12px;color:#4B5563">keyakinan</div></div></div>'
        f'<div style="display:flex;flex-direction:column;gap:8px">{rows}</div>'
        f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px">{tiles}</div>'
        f'<div class="fl-note">{esc(act.get("advice", ""))}</div></div>'
    )


def sensor_tiles(f: dict | None, animate: bool = False) -> str:
    f = f or {}
    def n(v, unit="", dec=1):
        try:
            return f"{float(v):.{dec}f}{unit}".replace(".", ",")
        except (TypeError, ValueError):
            return "–"
    items = [
        ("Jarak", n(f.get("distance_cm"), " cm"), "HC-SR04"),
        ("Gerak (variasi)", n(f.get("distance_std"), "", 2), "makin besar = makin gelisah"),
        ("Selisih posisi", n(f.get("distance_delta"), " cm"), "dari posisi duduk normal"),
        ("Cahaya ruangan", n(f.get("light_pct"), "%", 0), "sensor LDR"),
        ("HP di dock", "Ya" if f.get("dock") else ("Tidak" if f else "–"), "sensor dock"),
    ]
    cls = "fl-kpi fl-anim" if animate else "fl-kpi"
    tiles = "".join(f'<div class="{cls}" style="--i:{n + 2}"><div class="lbl">{a}</div><div class="val">{b}</div><div class="hint">{c}</div></div>'
                    for n, (a, b, c) in enumerate(items))
    return f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(150px,100%),1fr));gap:12px;margin:6px 0 4px">{tiles}</div>'


def strip_md_bold(text: str) -> str:
    """Ubah **tebal** ala markdown menjadi <b> dengan aman."""
    parts = esc(text).split("**")
    return "".join(f"<b>{p}</b>" if i % 2 else p for i, p in enumerate(parts))


# ---------- QR lampu (ditempel di bawah lampu, discan dari aplikasi Android) ----------
def pairing_payload(device_code: str, secret: str) -> str:
    """Isi QR. Formatnya dibaca aplikasi Android (core/Pairing.kt)."""
    from urllib.parse import quote

    return f"focuslamp://pair?d={quote(device_code.strip())}&k={quote(secret.strip())}"


def qr_sticker_png(device_code: str, secret: str, name: str = "") -> bytes:
    """Stiker siap cetak: QR + nama lampu + petunjuk singkat (PNG)."""
    import io

    import segno
    from PIL import Image, ImageDraw, ImageFont

    buf = io.BytesIO()
    segno.make(pairing_payload(device_code, secret), error="m").save(buf, kind="png", scale=10, border=3)
    qr = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    w = max(qr.width, 600)
    canvas = Image.new("RGB", (w, qr.height + 150), "white")
    canvas.paste(qr, ((w - qr.width) // 2, 10))

    def font(size: int):
        for f in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"):
            try:
                return ImageFont.truetype(f, size)
            except OSError:
                continue
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()

    draw = ImageDraw.Draw(canvas)
    lines = [(name or f"FocusLamp {device_code}", font(30), "#0F172A"),
             (f"Kode lampu: {device_code}", font(22), "#0F766E"),
             ("Scan di aplikasi FocusLamp, lalu taruh HP di dock", font(18), "#4B5563")]
    y = qr.height + 18
    for text, f, color in lines:
        tw = draw.textlength(text, font=f)
        draw.text(((w - tw) / 2, y), text, font=f, fill=color)
        y += 42
    out = io.BytesIO()
    canvas.save(out, format="PNG")
    return out.getvalue()


def show_qr(device_code: str, secret: str, name: str = "", key: str = "qr") -> None:
    try:
        png = qr_sticker_png(device_code, secret, name)
    except ImportError:
        st.warning("Paket pembuat QR belum terpasang. Jalankan sekali: `pip install segno`, lalu buka lagi halaman ini. "
                   f"Kode pairing lampu {device_code}: `{secret}` (catat dulu, hanya ditampilkan sekali).")
        return
    c1, c2 = st.columns([1, 1.4], gap="medium")
    c1.image(png, caption=f"QR untuk {device_code}", width=260)
    with c2:
        st.markdown(f'<div class="fl-warn">QR ini <b>hanya ditampilkan sekali</b>. Unduh lalu cetak, tempel di bawah lampu '
                    f'<b>{esc(device_code)}</b>. Kode di dalamnya: <code>{esc(secret)}</code></div>', unsafe_allow_html=True)
        st.write("")
        st.download_button("Unduh stiker QR (PNG)", png, f"qr_focuslamp_{device_code}.png", "image/png",
                           icon=":material/download:", key=f"{key}_dl")
        st.caption("Pengguna cukup scan QR ini dari aplikasi Android, lalu menaruh HP di dock dalam 2 menit. "
                   "Kalau lampu dipakai orang lain, akun lama otomatis terlepas.")
