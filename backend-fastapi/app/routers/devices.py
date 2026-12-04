"""Perangkat: pairing, data live (MQTT), dan perintah sesi ke ESP32."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from ..deps import ensure_device_owner, get_current_user, get_state
from ..schemas import ClaimIn, DeviceOut, MessageOut, SessionCmdIn
from ..state import AppState
from ..utils import live_snapshot, to_jsonable

router = APIRouter(tags=["Perangkat"])


@router.get("/devices", response_model=list[DeviceOut], summary="Daftar lampu milik akun ini")
def my_devices(user: dict[str, Any] = Depends(get_current_user), state: AppState = Depends(get_state)):
    return state.db.list_user_devices(user["id"])


@router.post("/devices/claim", response_model=MessageOut, summary="Tautkan lampu dengan kode pairing")
def claim(body: ClaimIn, user: dict[str, Any] = Depends(get_current_user), state: AppState = Depends(get_state)):
    ok, msg = state.db.claim_device(user["id"], body.device_code, body.claim_secret, body.name)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@router.delete("/devices/{device_code}", response_model=MessageOut, summary="Lepas tautan lampu dari akun")
def unclaim(device_code: str, user: dict[str, Any] = Depends(get_current_user), state: AppState = Depends(get_state)):
    ok, msg = state.db.unclaim_device(user["id"], device_code)
    if not ok:
        raise HTTPException(status_code=404, detail=msg)
    return {"ok": True, "message": msg}


@router.get("/devices/{device_code}/live", summary="Status, sensor, dan prediksi ML terbaru (polling 2-3 detik)")
def live(device_code: str, user: dict[str, Any] = Depends(get_current_user), state: AppState = Depends(get_state)):
    code = ensure_device_owner(state, user, device_code)
    return live_snapshot(state, code)


@router.get("/devices/{device_code}/events", summary="Event terbaru dari lampu (AWAY_START by ml/jarak, dll.)")
def events(
    device_code: str,
    limit: int = Query(50, ge=1, le=500),
    user: dict[str, Any] = Depends(get_current_user),
    state: AppState = Depends(get_state),
):
    code = ensure_device_owner(state, user, device_code)
    with state.mqtt.lock:
        rows = [dict(e) for e in state.mqtt.event_history if str(e.get("device", code)) == code]
    rows = [{k: v for k, v in r.items() if not k.startswith("_") or k == "_recv_wib"} for r in rows]
    return to_jsonable(rows[-limit:][::-1])


@router.post("/devices/{device_code}/session", response_model=MessageOut, summary="Mulai/hentikan sesi atau ubah durasi")
def session_cmd(
    device_code: str,
    body: SessionCmdIn,
    user: dict[str, Any] = Depends(get_current_user),
    state: AppState = Depends(get_state),
):
    code = ensure_device_owner(state, user, device_code)
    payload: dict[str, Any] = {"action": body.action}
    if body.action == "set_duration":
        if body.duration_min is None:
            raise HTTPException(status_code=422, detail="duration_min wajib diisi untuk set_duration.")
        payload["duration_min"] = body.duration_min
    elif body.action == "start" and body.duration_min is not None:
        payload["duration_min"] = body.duration_min
    elif body.action == "set_mode":
        if body.demo is None:
            raise HTTPException(status_code=422, detail="demo (true/false) wajib diisi untuk set_mode.")
        payload["demo"] = body.demo
    ok, msg = state.mqtt.send_cmd(payload, device_code=code)
    if not ok:
        raise HTTPException(status_code=503, detail=msg)
    return {"ok": True, "message": msg}
