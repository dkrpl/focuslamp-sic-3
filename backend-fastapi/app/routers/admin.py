"""Panel admin: ringkasan sistem, kelola user & perangkat, audit log, ekspor anonim."""
from __future__ import annotations

from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from ..deps import get_state, require_admin
from ..schemas import AdminDeviceIn, AdminUserPatch, DeviceOut, MessageOut, UserOut
from ..state import AppState
from ..utils import df_records

router = APIRouter(prefix="/admin", tags=["Admin"])

EXPORT_COLUMNS = [
    "user_hash", "device", "session_id", "start_ts", "end_ts", "target_s", "focus_s", "completion_ratio",
    "result", "end_reason", "away_count", "away_total_s", "dock_lift_count", "avg_light_raw", "demo",
]


@router.get("/overview", summary="Ringkasan jumlah user, perangkat, sesi, prediksi")
def overview(admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)):
    out = state.db.admin_overview()
    out["mqtt_connected"] = bool(state.mqtt.conn.get("connected"))
    out["ml_ready"] = state.ml.is_ready
    out["llm"] = state.llm.status_label()
    return out


@router.get("/users", response_model=list[UserOut])
def users(admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)):
    return state.db.admin_list_users()


@router.patch("/users/{user_id}", response_model=MessageOut, summary="Aktif/nonaktifkan user atau ubah role")
def update_user(
    user_id: str, body: AdminUserPatch, admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)
):
    ok, msg = state.db.admin_update_user(admin["id"], user_id, is_active=body.is_active, role=body.role)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@router.get("/devices", response_model=list[DeviceOut])
def devices(admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)):
    return state.db.admin_list_devices()


@router.post("/devices", status_code=201, summary="Daftarkan lampu baru (kode pairing ditampilkan SEKALI)")
def register_device(body: AdminDeviceIn, admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)):
    ok, msg, secret = state.db.admin_register_device(admin["id"], body.device_code, body.name)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg, "device_code": body.device_code.strip(), "claim_secret": secret}


@router.post("/devices/{device_code}/pairing", summary="Buat kode pairing + QR baru (ditampilkan SEKALI)")
def rotate_pairing(device_code: str, admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)):
    ok, msg, secret = state.db.admin_rotate_secret(admin["id"], device_code)
    if not ok:
        raise HTTPException(status_code=404, detail=msg)
    return {"ok": True, "message": msg, "device_code": device_code.strip(), "claim_secret": secret}


@router.post("/devices/{device_code}/unclaim", response_model=MessageOut, summary="Lepas paksa kepemilikan lampu")
def force_unclaim(device_code: str, admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)):
    ok, msg = state.db.admin_force_unclaim_device(admin["id"], device_code)
    if not ok:
        raise HTTPException(status_code=404, detail=msg)
    return {"ok": True, "message": msg}


@router.get("/audit")
def audit(
    limit: int = Query(100, ge=1, le=1000), admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)
):
    return df_records(state.db.admin_audit_logs_df(limit))


@router.get("/export/sessions.csv", summary="Ekspor sesi semua user tanpa identitas (anonim)")
def export_sessions(admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)):
    df = state.db.admin_export_anonymized_sessions_df()
    if df.empty:
        df = pd.DataFrame(columns=EXPORT_COLUMNS)
    csv = df.to_csv(index=False)
    return Response(
        content=csv,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="focuslamp_sesi_anonim.csv"'},
    )


@router.post("/model/reload", summary="Muat ulang model setelah training baru")
def reload_model(admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)):
    state.ml.reload()
    return {"ok": state.ml.is_ready, "message": "Model dimuat ulang." if state.ml.is_ready else state.ml.load_error}


@router.post("/sync", response_model=MessageOut, summary="Kirim data tertunda ke Firebase (atau MySQL)")
def sync(admin: dict[str, Any] = Depends(require_admin), state: AppState = Depends(get_state)):
    n, msg = state.db.flush_pending_to_mysql()
    return {"ok": True, "message": msg}
