"""Tanya AI: tombol chat melayang di pojok kanan bawah (seperti chat customer service)."""
from __future__ import annotations

import streamlit as st

import ui
from common import api, call, selected_device

QUICK = [
    ("Kenapa kondisiku begini?", "Kenapa sistem memprediksi kondisi belajar saya seperti sekarang berdasarkan data sensor terbaru?"),
    ("Cahaya mejaku cukup?", "Bagaimana kondisi pencahayaan ruang belajar saya berdasarkan sensor LDR dan apa sarannya?"),
    ("Ringkas riwayatku", "Ringkas riwayat belajar saya dan beri saran supaya lebih fokus."),
]


def _provider_text(p: str | None) -> str:
    if not p:
        return ""
    if p == "fallback":
        return "jawaban ringkas dari data lokal (LLM belum aktif)"
    return p.replace("ollama:", "Ollama · ").replace("gemini:", "Gemini · ")


def _ask(question: str) -> None:
    msgs = st.session_state["chat_msgs"]
    msgs.append({"role": "user", "content": question})
    with st.spinner("AI sedang membaca datamu…"):
        res = call(api().chat, question, selected_device(), default=None)
    if res:
        msgs.append({"role": "assistant", "content": res["reply"], "provider": res["provider_used"]})


def _quick_picked() -> None:
    label = st.session_state.get("chat_quick")
    st.session_state["chat_quick"] = None
    st.session_state["chat_pending"] = dict(QUICK).get(label)


def _panel() -> None:
    client = api()
    if "chat_status" not in st.session_state:
        st.session_state["chat_status"] = call(client.assistant_status, default={}, quiet=True) or {}
    if "chat_msgs" not in st.session_state:
        st.session_state["chat_msgs"] = call(client.chat_history, default=[], quiet=True) or []
    status = st.session_state["chat_status"]
    st.markdown(
        '<div style="display:flex;align-items:center;gap:10px;margin-bottom:6px">'
        '<div style="width:36px;height:36px;border-radius:12px;background:#0F3F38;display:flex;align-items:center;justify-content:center">'
        '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="7" stroke="#5EEAD4" stroke-width="3"/>'
        '<circle cx="12" cy="12" r="2.5" fill="#5EEAD4"/></svg></div><div><b>Tanya AI FocusLamp</b><br>'
        f'<span style="font-size:12px;color:#4B5563">{ui.esc(status.get("label", "AI Assistant"))}</span></div></div>',
        unsafe_allow_html=True,
    )
    box = st.container(height=320, border=False, key="fl_chatbox")
    with box:
        if not st.session_state["chat_msgs"]:
            with st.chat_message("assistant", avatar=":material/lightbulb:"):
                st.write("Halo! Aku bisa menjelaskan kondisi belajarmu dari data lampu. Mau tanya apa?")
        for m in st.session_state["chat_msgs"]:
            with st.chat_message(m["role"], avatar=":material/lightbulb:" if m["role"] == "assistant" else ":material/person:"):
                st.markdown(m["content"])
                if m.get("provider"):
                    st.caption(_provider_text(m["provider"]))
    st.pills("Pertanyaan cepat", [label for label, _ in QUICK], key="chat_quick", label_visibility="collapsed",
             on_change=_quick_picked)
    q = st.chat_input("Tulis pertanyaan…", key="chat_input")
    pending = st.session_state.pop("chat_pending", None) or (q.strip() if q else None)
    if pending:
        _ask(pending)
        st.rerun()
    if st.toggle("Lihat data yang dibaca AI", key="chat_ctx"):
        st.caption("AI hanya boleh memakai data di bawah ini, tidak boleh mengarang angka.")
        st.json(call(client.assistant_context, selected_device(), default={}, quiet=True) or {}, expanded=False)


def floating() -> None:
    with st.container(key="fl_chat"):
        with st.popover("Tanya AI", icon=":material/chat:"):
            _panel()
