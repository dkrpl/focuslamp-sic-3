"""Fungsi bantu: konversi DataFrame/numpy ke JSON, ringkasan riwayat, dan konteks LLM."""
from __future__ import annotations

import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd

from .state import AppState

WIB = timezone(timedelta(hours=7))
ACTIVE_STATES = {"FOCUS", "AWAY"}


def to_jsonable(obj: Any) -> Any:
    """Ubah numpy/pandas/NaN menjadi tipe JSON biasa (rekursif)."""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, pd.DataFrame):
        return to_jsonable(obj.to_dict(orient="records"))
    if isinstance(obj, pd.Series):
        return to_jsonable(obj.tolist())
    if isinstance(obj, np.ndarray):
        return to_jsonable(obj.tolist())
    if isinstance(obj, np.generic):
        return to_jsonable(obj.item())
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    return obj


def df_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    if df is None or df.empty:
        return []
    return to_jsonable(df.to_dict(orient="records"))


def public_prediction(pred: dict[str, Any] | None) -> dict[str, Any] | None:
    if not pred:
        return None
    return to_jsonable({k: v for k, v in pred.items() if not str(k).startswith("_")})


def strip_private(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if not data:
        return None
    return {k: v for k, v in data.items() if not str(k).startswith("_") or k == "_recv_wib"}


def sim_device_code(user: dict[str, Any]) -> str:
    """Kode perangkat virtual untuk Mode Simulasi per user (tidak mengganggu lampu asli)."""
    return f"sim-{user['username']}"[:64]


def live_snapshot(state: AppState, device_code: str) -> dict[str, Any]:
    snap = state.mqtt.snapshot(device_code)
    telemetry = snap["telemetry"]
    status = snap["status"]
    last_epoch = max(
        float((telemetry or {}).get("_recv_epoch", 0) or 0),
        float((status or {}).get("_recv_epoch", 0) or 0),
    )
    age = time.time() - last_epoch if last_epoch else None
    online = age is not None and age <= state.settings.live_stale_sec
    dev_state = str((telemetry or status or {}).get("state") or "").upper() or None
    prediction = snap["prediction"]
    return {
        "device_code": device_code,
        "mqtt": {
            "configured": state.mqtt.configured(),
            "connected": bool(snap["conn"].get("connected")),
            "since": snap["conn"].get("since"),
            "last_error": snap["conn"].get("last_error"),
        },
        "online": online,
        "last_seen_sec": round(age, 1) if age is not None else None,
        "state": dev_state,
        # Android memakai flag ini untuk Focus Shield (mode Jangan Ganggu otomatis)
        "in_session": dev_state in ACTIVE_STATES if dev_state else False,
        "status": strip_private(status),
        "telemetry": strip_private(telemetry),
        "prediction": public_prediction(prediction),
        "server_time_wib": datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S"),
    }


def prediction_from_db_row(row: dict[str, Any], state: AppState) -> dict[str, Any]:
    from .services.ml_service import ACTUATOR_MAP

    label = str(row.get("label"))
    return {
        "label": label,
        "confidence": float(row.get("confidence") or 0.0),
        "probabilities": None,
        "model_name": (state.ml.bundle or {}).get("model_name") if state.ml.bundle else None,
        "actuator": ACTUATOR_MAP.get(label, {}),
        "features": {
            "distance_cm": row.get("distance_cm"),
            "distance_std": row.get("distance_std"),
            "distance_delta": row.get("distance_delta"),
            "light_pct": row.get("light_pct"),
            "dock": bool(row.get("dock")),
        },
        "timestamp_wib": row.get("timestamp_wib"),
        "source": row.get("source"),
        "device_code": row.get("device_code"),
    }


def latest_prediction_for_user(state: AppState, user: dict[str, Any], device_code: str | None = None) -> dict[str, Any] | None:
    """Prediksi terbaru milik user: MQTT live (lampu miliknya) -> simulasi -> riwayat database."""
    codes: list[str] = []
    if device_code:
        codes.append(device_code)
    codes += [d["device_code"] for d in state.db.list_user_devices(user["id"]) if d["device_code"] not in codes]
    codes.append(sim_device_code(user))
    candidates = []
    for code in codes:
        pred = state.mqtt.snapshot(code)["prediction"]
        if pred:
            candidates.append(pred)
    if candidates:
        return max(candidates, key=lambda p: str(p.get("timestamp_wib") or ""))
    df = state.db.get_user_predictions_df(user["id"], limit=1)
    if df.empty:
        return None
    return prediction_from_db_row(df.iloc[-1].to_dict(), state)


def prediction_history_summary(state: AppState, user_id: str) -> dict[str, Any] | None:
    df = state.db.get_user_predictions_df(user_id, limit=500)
    if df.empty:
        return None
    return {
        "total_rekaman": int(len(df)),
        "distribusi_kelas": {str(k): int(v) for k, v in df["label"].value_counts().items()},
        "rata_rata_jarak_cm": round(float(df["distance_cm"].mean()), 1),
        "rata_rata_cahaya_pct": round(float(df["light_pct"].mean()), 1),
        "sumber_data": {str(k): int(v) for k, v in df["source"].value_counts().items()},
    }


def session_summary(sessions_df: pd.DataFrame) -> dict[str, Any] | None:
    if sessions_df is None or sessions_df.empty:
        return None
    df = sessions_df.copy()
    done = df["result"] == "SELESAI"
    return {
        "total_sesi": int(len(df)),
        "sesi_selesai": int(done.sum()),
        "tingkat_selesai_pct": round(float(done.mean()) * 100, 1),
        "rata_rata_fokus_menit": round(float(df["focus_s"].mean()) / 60, 1),
        "total_fokus_menit": round(float(df["focus_s"].sum()) / 60, 1),
        "rata_rata_hp_diangkat_per_sesi": round(float(df["dock_lift_count"].mean()), 2),
        "rata_rata_pergi_per_sesi": round(float(df["away_count"].mean()), 2),
        "alasan_berhenti": {str(k): int(v) for k, v in df["end_reason"].value_counts().items()},
    }


def weekly_stats(sessions_df: pd.DataFrame, daily_goal_min: int, days: int = 7) -> dict[str, Any]:
    today = datetime.now(WIB).date()
    day_list = [today - timedelta(days=i) for i in range(days - 1, -1, -1)]
    per_day = {d: {"focus_min": 0.0, "sessions": 0, "completed": 0} for d in day_list}
    if sessions_df is not None and not sessions_df.empty:
        df = sessions_df.copy()
        df["tanggal"] = pd.to_datetime(df["start_ts"], unit="s", utc=True).dt.tz_convert("Asia/Jakarta").dt.date
        for _, r in df.iterrows():
            if r["tanggal"] in per_day:
                slot = per_day[r["tanggal"]]
                slot["focus_min"] += float(r["focus_s"]) / 60
                slot["sessions"] += 1
                slot["completed"] += int(r["result"] == "SELESAI")
    hari = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
    rows = [
        {
            "date": d.isoformat(),
            "day": hari[d.weekday()],
            "focus_min": round(v["focus_min"], 1),
            "sessions": v["sessions"],
            "completed": v["completed"],
        }
        for d, v in per_day.items()
    ]
    total_sessions = sum(r["sessions"] for r in rows)
    total_completed = sum(r["completed"] for r in rows)
    today_min = rows[-1]["focus_min"]
    return {
        "days": rows,
        "today_focus_min": today_min,
        "daily_goal_min": daily_goal_min,
        "today_goal_pct": round(min(100.0, today_min / daily_goal_min * 100), 1) if daily_goal_min else 0.0,
        "week_focus_min": round(sum(r["focus_min"] for r in rows), 1),
        "week_sessions": total_sessions,
        "week_completion_pct": round(total_completed / total_sessions * 100, 1) if total_sessions else 0.0,
    }


def serialize_recommendation(rec: dict[str, Any]) -> dict[str, Any]:
    if not rec.get("ok"):
        return {"ok": False, "pesan": rec.get("pesan", "Belum cukup data.")}
    tabel = rec["tabel"].reset_index()
    mj = rec.get("mj")
    out = {
        "ok": True,
        "durasi_saran_min": rec["durasi"],
        "durasi_sekarang_min": rec["durasi_sekarang"],
        "minggu_ke": rec["minggu"],
        "tingkat_selesai": rec["tingkat_selesai"],
        "durasi_aman_min": rec["durasi_aman"],
        # Poin memakai **tebal** gaya markdown; Android bisa menghapus tanda bintang
        "poin": rec["poin"],
        "tabel_mingguan": df_records(tabel),
        "kurva_bertahan": {"menit": rec["grid"], "peluang": rec["S"], "horizon_menit": rec["horizon"]},
        "jam_terbaik": None,
    }
    if mj is not None:
        out["jam_terbaik"] = {"jam": mj["jam"], "peluang": mj["peluang"], "akurasi_cv": mj["akurasi"], "n_sesi": mj["n"]}
    return to_jsonable(out)
