"""AI Assistant (Ollama lokal utama, Gemini cadangan) dengan konteks data nyata (grounded)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from ..deps import get_current_user, get_state
from ..schemas import ChatIn, ChatOut
from ..services.llm_service import build_grounded_context
from ..state import AppState
from ..services.analytics_service import jadwal_per_hari
from ..utils import latest_prediction_for_user, prediction_history_summary, session_summary, to_jsonable

router = APIRouter(tags=["AI Assistant"])

QUICK_QUESTIONS = [
    "Kenapa sistem memprediksi kondisi belajar saya seperti sekarang berdasarkan data sensor terbaru?",
    "Bagaimana kondisi pencahayaan ruang belajar saya berdasarkan sensor LDR dan apa sarannya?",
    "Ringkas riwayat belajar saya dan beri saran supaya lebih fokus.",
]


def build_user_context(state: AppState, user: dict[str, Any], device_code: str | None = None) -> dict[str, Any]:
    latest = latest_prediction_for_user(state, user, device_code)
    ctx = build_grounded_context(latest, prediction_history_summary(state, user["id"]), state.ml.metrics)
    ctx["ringkasan_sesi_belajar"] = session_summary(state.db.get_user_sessions_df(user["id"])) or {
        "status": "Belum ada sesi belajar tercatat."
    }
    ctx["target_harian_menit"] = user["daily_goal_min"]
    ctx["saran_per_hari"] = jadwal_per_hari(state.db.get_user_sessions_df(user["id"]))
    return to_jsonable(ctx)


@router.get("/assistant/status", summary="Provider LLM aktif & kesiapan Ollama")
def assistant_status(user: dict[str, Any] = Depends(get_current_user), state: AppState = Depends(get_state)):
    return {
        "label": state.llm.status_label(),
        "provider": state.llm.provider,
        "order": state.llm.provider_order(),
        "ollama": state.llm.check_ollama() if "ollama" in state.llm.provider_order() else None,
        "quick_questions": QUICK_QUESTIONS,
    }


@router.get("/assistant/context", summary="Lihat data yang dikirim ke LLM (transparansi grounding)")
def assistant_context(
    device_code: str | None = None,
    user: dict[str, Any] = Depends(get_current_user),
    state: AppState = Depends(get_state),
):
    return build_user_context(state, user, device_code)


@router.post("/assistant/chat", response_model=ChatOut, summary="Tanya AI tentang kondisi & riwayat belajar")
def chat(body: ChatIn, user: dict[str, Any] = Depends(get_current_user), state: AppState = Depends(get_state)):
    ctx = build_user_context(state, user, body.device_code)
    # Dashboard web khusus admin -> penjelasan teknis; akun biasa (mis. lewat API) -> bahasa sehari-hari
    result = state.llm.ask(body.question, ctx, audience="admin" if user.get("role") == "admin" else "user")
    if result.get("provider_used") != "validation":
        state.db.save_chat_log(user["id"], result["provider_used"], body.question.strip(), result["reply"])
    return {
        "ok": bool(result.get("ok")),
        "reply": result["reply"],
        "provider_used": result["provider_used"],
        "context": ctx if body.include_context else None,
    }


@router.get("/assistant/history", summary="Riwayat percakapan AI milik akun ini")
def history(
    limit: int = Query(30, ge=1, le=200),
    user: dict[str, Any] = Depends(get_current_user),
    state: AppState = Depends(get_state),
):
    return state.db.get_user_chat_history(user["id"], limit=limit)
