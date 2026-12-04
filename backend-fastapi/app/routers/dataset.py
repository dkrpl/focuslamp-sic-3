"""Rekam dataset dari dashboard (khusus admin): kalibrasi, mulai/batal rekam, ringkasan, unduh, hapus take."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..deps import ensure_device_owner, get_state, require_admin
from ..services.dataset_recorder import MAX_SAMPLES, MIN_SAMPLES, DatasetRecorder, RecorderError
from ..state import AppState

router = APIRouter(prefix="/dataset", tags=["Rekam Dataset"])


class RecordIn(BaseModel):
    label: Literal["OPTIMAL_FOCUS", "LOW_LIGHT_RISK", "DISTRACTED", "AWAY"]
    samples: int = Field(30, ge=MIN_SAMPLES, le=MAX_SAMPLES)


class DeleteTakeIn(BaseModel):
    take_id: str = Field(..., min_length=3, max_length=60)


def _recorder(state: AppState) -> DatasetRecorder:
    if state.recorder is None:
        raise HTTPException(status_code=503, detail="Perekam dataset tidak aktif.")
    return state.recorder


def _run(fn, *args) -> Any:
    try:
        return fn(*args)
    except RecorderError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/summary", summary="Ringkasan dataset: baris & take per kondisi")
def summary(_: dict = Depends(require_admin), state: AppState = Depends(get_state)):
    return _run(_recorder(state).summary)


@router.get("/recorder/{device_code}", summary="Status perekam untuk satu lampu (dipanggil berulang oleh dashboard)")
def recorder_status(device_code: str, admin: dict = Depends(require_admin), state: AppState = Depends(get_state)):
    code = ensure_device_owner(state, admin, device_code)
    out = _recorder(state).status(code)
    out["mqtt_connected"] = bool(state.mqtt.conn.get("connected"))
    return out


@router.post("/recorder/{device_code}/calibrate", summary="Kalibrasi jarak duduk normal (median 3 bacaan berikutnya)")
def calibrate(device_code: str, admin: dict = Depends(require_admin), state: AppState = Depends(get_state)):
    code = ensure_device_owner(state, admin, device_code)
    return _run(_recorder(state).calibrate, code)


@router.post("/recorder/{device_code}/start", summary="Mulai rekam satu take untuk satu kondisi")
def start(device_code: str, body: RecordIn, admin: dict = Depends(require_admin), state: AppState = Depends(get_state)):
    code = ensure_device_owner(state, admin, device_code)
    return _run(_recorder(state).start, code, body.label, body.samples)


@router.post("/recorder/{device_code}/cancel", summary="Batalkan rekaman yang sedang berjalan (data dibuang)")
def cancel(device_code: str, admin: dict = Depends(require_admin), state: AppState = Depends(get_state)):
    code = ensure_device_owner(state, admin, device_code)
    return _recorder(state).cancel(code)


@router.post("/takes/delete", summary="Hapus satu take yang salah rekam (file lama dicadangkan)")
def delete_take(body: DeleteTakeIn, _: dict = Depends(require_admin), state: AppState = Depends(get_state)):
    return _run(_recorder(state).delete_take, body.take_id)


@router.get("/csv", summary="Unduh file dataset CSV (untuk diunggah ke Google Colab)")
def download_csv(_: dict = Depends(require_admin), state: AppState = Depends(get_state)):
    rec = _recorder(state)
    return Response(rec.csv_bytes(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{rec.path.name}"'})
