"""Service inferensi ML 4-kelas & pemetaan aksi aktuator FocusLamp (Stage 3)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

FEATURE_COLS = ["distance_cm", "distance_std", "distance_delta", "light_pct", "dock"]
CLASS_ORDER = ["OPTIMAL_FOCUS", "LOW_LIGHT_RISK", "DISTRACTED", "AWAY"]

# Pemetaan kelas prediksi ML -> respons aktuator fisik ESP32 (NeoPixel, OLED, Buzzer)
ACTUATOR_MAP: dict[str, dict[str, Any]] = {
    "OPTIMAL_FOCUS": {
        "title": "Fokus Optimal",
        "badge_bg": "#E3F6EC",
        "badge_fg": "#1E8E55",
        "ring_color": "#FFFFFF",
        "ring_glow": "rgba(47, 191, 113, 0.45)",
        "lamp_action": "NeoPixel putih stabil nyaman (kecerahan 130/255)",
        "oled_text": "AI:OPTIMAL",
        "buzzer_action": "Diam (kondisi ideal)",
        "advice": "Pertahankan postur duduk, pencahayaan, dan biarkan HP tetap di dock.",
    },
    "LOW_LIGHT_RISK": {
        "title": "Cahaya Ruangan Kurang",
        "badge_bg": "#FFF4DB",
        "badge_fg": "#8A5A00",
        "ring_color": "#FFD278",
        "ring_glow": "rgba(242, 179, 61, 0.55)",
        "lamp_action": "NeoPixel naik kecerahan hangat maksimal (200/255)",
        "oled_text": "AI:CAHAYA KURANG",
        "buzzer_action": "Nada ringan 1x (1319 Hz)",
        "advice": "Ruangan terlalu redup dan berisiko membuat mata cepat lelah; lampu otomatis diterangkan.",
    },
    "DISTRACTED": {
        "title": "Terdistraksi / Gelisah",
        "badge_bg": "#FDE8E8",
        "badge_fg": "#B42318",
        "ring_color": "#FFB000",
        "ring_glow": "rgba(255, 176, 0, 0.55)",
        "lamp_action": "NeoPixel kuning berkedip cepat sebagai peringatan",
        "oled_text": "AI:TERGANGGU",
        "buzzer_action": "Bunyi peringatan 2x (2200 Hz)",
        "advice": "Postur tidak stabil atau HP terangkat dari dock. Kembalikan HP ke dock dan kembali tenang.",
    },
    "AWAY": {
        "title": "Meninggalkan Meja",
        "badge_bg": "#F3E5F5",
        "badge_fg": "#7B1FA2",
        "ring_color": "#E5484D",
        "ring_glow": "rgba(229, 72, 77, 0.45)",
        "lamp_action": "NeoPixel merah redup berkedip lambat + timer dijeda",
        "oled_text": "AI:DITINGGAL",
        "buzzer_action": "Nada peringatan (1500 Hz)",
        "advice": "Pengguna tidak terdeteksi di meja belajar. Segera kembali sebelum sesi berakhir.",
    },
}


class FocusMLService:
    """Memuat artefak model Scikit-learn Stage 3 dan melayani inferensi live."""

    def __init__(self, model_path: Path, metrics_path: Path):
        self.model_path = Path(model_path)
        self.metrics_path = Path(metrics_path)
        self.bundle: dict[str, Any] | None = None
        self.metrics: dict[str, Any] | None = None
        self.load_error: str | None = None
        self.reload()

    def reload(self) -> None:
        self.load_error = None
        if self.model_path.exists():
            try:
                self.bundle = joblib.load(self.model_path)
            except Exception as exc:
                self.bundle = None
                self.load_error = f"Gagal memuat model: {exc}"
        else:
            self.bundle = None
            self.load_error = f"File model belum ada: {self.model_path}"

        if self.metrics_path.exists():
            try:
                self.metrics = json.loads(self.metrics_path.read_text(encoding="utf-8"))
            except Exception:
                self.metrics = None
        else:
            self.metrics = None

    @property
    def is_ready(self) -> bool:
        return self.bundle is not None

    @property
    def is_real_sensor_data(self) -> bool:
        if self.metrics is not None:
            return bool(self.metrics.get("is_real_sensor_data", False))
        if self.bundle is not None:
            return bool(self.bundle.get("is_real_sensor_data", False))
        return False

    def predict(
        self,
        distance_cm: float,
        distance_std: float,
        distance_delta: float,
        light_pct: int | float,
        dock: bool | int,
    ) -> dict[str, Any]:
        """Jalankan prediksi ML 4-kelas dari 5 fitur sensor FocusLamp."""
        if not self.is_ready or self.bundle is None:
            raise RuntimeError(self.load_error or "Model ML belum siap. Jalankan ml/train_stage3.py dulu.")

        model = self.bundle["model"]
        feature_cols = self.bundle.get("feature_cols", FEATURE_COLS)
        row = pd.DataFrame(
            [
                {
                    "distance_cm": float(distance_cm),
                    "distance_std": float(distance_std),
                    "distance_delta": float(distance_delta),
                    "light_pct": float(light_pct),
                    "dock": 1 if bool(dock) else 0,
                }
            ]
        )[feature_cols]

        label = str(model.predict(row)[0])
        probs: dict[str, float] = {}
        confidence = 1.0
        if hasattr(model, "predict_proba"):
            raw_probs = model.predict_proba(row)[0]
            classes = [str(c) for c in model.classes_]
            probs = {cls: round(float(p), 4) for cls, p in zip(classes, raw_probs)}
            confidence = probs.get(label, float(max(raw_probs)))

        return {
            "label": label,
            "confidence": round(confidence, 4),
            "probabilities": probs,
            "model_name": self.bundle.get("model_name", "Scikit-learn"),
            "actuator": ACTUATOR_MAP.get(label, ACTUATOR_MAP["OPTIMAL_FOCUS"]),
            "features": {
                "distance_cm": round(float(distance_cm), 2),
                "distance_std": round(float(distance_std), 2),
                "distance_delta": round(float(distance_delta), 2),
                "light_pct": int(round(float(light_pct))),
                "dock": bool(dock),
            },
        }
