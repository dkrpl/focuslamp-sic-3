"""Info model ML, gambar evaluasi, dan prediksi Mode Simulasi."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ..deps import ensure_device_owner, get_current_user, get_state
from ..schemas import PredictIn
from ..state import AppState
from ..utils import public_prediction, sim_device_code, to_jsonable

router = APIRouter(tags=["Model ML"])

ALLOWED_IMAGES = {"confusion_matrix.png", "feature_importance.png", "class_distribution.png"}


@router.get("/model/metrics", summary="Metrik evaluasi model (akurasi, F1, confusion matrix, dll.)")
def model_metrics(state: AppState = Depends(get_state)):
    bundle = state.ml.bundle or {}
    return to_jsonable(
        {
            "ready": state.ml.is_ready,
            "is_real_sensor_data": state.ml.is_real_sensor_data,
            "model_name": bundle.get("model_name"),
            "load_error": state.ml.load_error,
            "images": sorted(n for n in ALLOWED_IMAGES if (state.settings.model_path.parent / n).exists()),
            "metrics": state.ml.metrics,
        }
    )


@router.get("/model/images/{name}", summary="Gambar evaluasi model (PNG)")
def model_image(name: str, state: AppState = Depends(get_state)):
    if name not in ALLOWED_IMAGES:
        raise HTTPException(status_code=404, detail="Gambar tidak dikenal.")
    path = state.settings.model_path.parent / name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Gambar belum dibuat. Jalankan training terlebih dahulu.")
    return FileResponse(path, media_type="image/png")


@router.post("/predict", summary="Mode Simulasi: prediksi dari nilai sensor yang diisi manual")
def predict(body: PredictIn, user: dict[str, Any] = Depends(get_current_user), state: AppState = Depends(get_state)):
    if not state.ml.is_ready:
        raise HTTPException(status_code=503, detail=state.ml.load_error or "Model ML belum siap.")
    pred = state.ml.predict(body.distance_cm, body.distance_std, body.distance_delta, body.light_pct, body.dock)

    sent: dict[str, Any] | None = None
    if body.send_to_device:
        if not body.device_code:
            raise HTTPException(status_code=422, detail="device_code wajib diisi bila send_to_device=true.")
        code = ensure_device_owner(state, user, body.device_code)
        ok, msg = state.mqtt.send_cmd(
            {"action": "apply_prediction", "label": pred["label"], "confidence": pred["confidence"]}, device_code=code
        )
        sent = {"ok": ok, "message": msg}

    # Simulasi dicatat di perangkat virtual per user agar tidak menimpa data lampu asli
    state.mqtt.record_simulation_prediction(pred, user_id=user["id"], device_code=sim_device_code(user))
    out = public_prediction(dict(pred, source="simulation", device_code=sim_device_code(user)))
    out["sent_to_device"] = sent
    return out
