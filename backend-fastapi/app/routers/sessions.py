"""Riwayat sesi, prediksi, statistik mingguan, rekomendasi durasi, dan gamifikasi."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from ..deps import get_current_user, get_state
from ..schemas import MessageOut, ReflectionIn
from ..services.analytics_service import (
    compute_gamification,
    compute_weekly_recommendation,
    generate_preview_two_week_sessions,
)
from ..state import AppState
from ..utils import WIB, df_records, serialize_recommendation, weekly_stats

import pandas as pd

router = APIRouter(tags=["Riwayat & Statistik"])


@router.get("/sessions", summary="Riwayat sesi belajar milik akun ini (terbaru dulu)")
def sessions(
    limit: int = Query(100, ge=1, le=1000),
    include_demo: bool = True,
    user: dict[str, Any] = Depends(get_current_user),
    state: AppState = Depends(get_state),
):
    df = state.db.get_user_sessions_df(user["id"])
    if df.empty:
        return []
    if not include_demo:
        df = df[~df["demo"].astype(bool)]
    df = df.sort_values("start_ts", ascending=False).head(limit).copy()
    df["start_wib"] = pd.to_datetime(df["start_ts"], unit="s", utc=True).dt.tz_convert(WIB).dt.strftime("%Y-%m-%d %H:%M")
    df["focus_min"] = (df["focus_s"] / 60).round(1)
    df["target_min"] = (df["target_s"] / 60).round(1)
    return df_records(df)


@router.post("/sessions/{session_id}/reflection", response_model=MessageOut, summary="Simpan refleksi & catatan literasi")
def reflection(
    session_id: str,
    body: ReflectionIn,
    user: dict[str, Any] = Depends(get_current_user),
    state: AppState = Depends(get_state),
):
    ids = set(state.db.get_user_sessions_df(user["id"]).get("id", pd.Series(dtype=str)).tolist())
    if session_id not in ids:
        raise HTTPException(status_code=404, detail="Sesi tidak ditemukan di akunmu.")
    ok, msg = state.db.save_reflection_and_literacy(
        user["id"], session_id, body.end_tag, body.end_note, body.book_title, body.pages_read, body.summary_note
    )
    return {"ok": ok, "message": msg}


@router.get("/literacy", summary="Catatan literasi (buku & halaman) milik akun ini")
def literacy(user: dict[str, Any] = Depends(get_current_user), state: AppState = Depends(get_state)):
    return df_records(state.db.get_user_literacy_df(user["id"]))


@router.get("/predictions", summary="Riwayat prediksi ML milik akun ini (lama -> baru)")
def predictions(
    limit: int = Query(200, ge=1, le=2000),
    device_code: str | None = None,
    user: dict[str, Any] = Depends(get_current_user),
    state: AppState = Depends(get_state),
):
    df = state.db.get_user_predictions_df(user["id"], limit=limit)
    if device_code and not df.empty:
        df = df[df["device_code"] == device_code]
    return df_records(df)


@router.get("/stats/weekly", summary="Ringkasan 7 hari, target harian, streak, focus score, badge")
def stats_weekly(user: dict[str, Any] = Depends(get_current_user), state: AppState = Depends(get_state)):
    sdf = state.db.get_user_sessions_df(user["id"])
    ldf = state.db.get_user_literacy_df(user["id"])
    out = weekly_stats(sdf, int(user["daily_goal_min"]))
    out["gamification"] = compute_gamification(sdf, ldf)
    return out


@router.get("/recommendation", summary="Saran durasi timer minggu ini (Kaplan-Meier + Random Forest)")
def recommendation(
    include_demo: bool = False,
    user: dict[str, Any] = Depends(get_current_user),
    state: AppState = Depends(get_state),
):
    df = state.db.get_user_sessions_df(user["id"])
    return serialize_recommendation(compute_weekly_recommendation(df, include_demo=include_demo))


@router.get("/recommendation/preview", summary="Contoh rekomendasi dari data CONTOH 2 minggu (bukan data asli)")
def recommendation_preview(user: dict[str, Any] = Depends(get_current_user)):
    out = serialize_recommendation(compute_weekly_recommendation(generate_preview_two_week_sessions(), include_demo=True))
    out["is_preview"] = True
    return out
