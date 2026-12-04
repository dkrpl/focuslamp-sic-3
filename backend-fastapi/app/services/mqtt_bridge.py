"""Jembatan MQTT backend FastAPI (EMQX Serverless TLS 8883) + Auto Live ML Inference + Persistensi DB Hibrida.

Alur sesuai Guideline Stage 3 (hal. 4) + Multi-User DB:
  Sensor ESP32 -> MQTT telemetry/session -> Model ML memprediksi 4 kelas ->
  Kirim `apply_prediction` ke ESP32 (trigger NeoPixel/OLED/Buzzer) +
  Simpan ke MySQL 8 (otomatis fallback SQLite bila MySQL sedang putus!).
"""
from __future__ import annotations

import json
import secrets
import ssl
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from .db_service import FocusDBService
from .ml_service import ACTUATOR_MAP, FocusMLService

WIB = timezone(timedelta(hours=7))
MAX_BUFFER = 500
INACTIVE_ACTUATOR_STATES = {"IDLE", "READY", "SELESAI", "END_PAKSA", "DITINGGAL"}


class FocusMqttWorker:
    """Mengelola koneksi MQTT multi-device (`sic8/focuslamp/+/#`), ML inference, dan simpan ke DB."""

    def __init__(
        self,
        ml_service: FocusMLService,
        db_service: FocusDBService | None = None,
        broker: str = "",
        port: int = 8883,
        username: str = "",
        password: str = "",
        device_code: str = "fl-01",
        topic_prefix: str = "sic8/focuslamp",
        use_tls: bool = True,
        enabled: bool = True,
        log_dir: Path | None = None,
    ):
        self.ml_service = ml_service
        self.db_service = db_service
        self.broker = broker.strip()
        self.port = int(port)
        self.username = username.strip()
        self.password = password
        self.device_code = device_code.strip() or "fl-01"
        self.topic_prefix = topic_prefix.rstrip("/")
        self.topic_base = f"{self.topic_prefix}/{self.device_code}"
        self.use_tls = use_tls
        self.enabled = enabled
        self.log_dir = log_dir or (Path(__file__).resolve().parents[2] / "data")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.pred_log_path = self.log_dir / "live_predictions.csv"
        self.session_log_path = self.log_dir / "sessions.csv"

        self.lock = threading.Lock()
        self.conn: dict[str, Any] = {"connected": False, "last_error": None, "since": None}
        self.latest_status: dict[str, dict[str, Any]] = {}
        self.latest_telemetry: dict[str, dict[str, Any]] = {}
        self.latest_prediction: dict[str, dict[str, Any]] = {}
        self.prediction_history: list[dict[str, Any]] = []
        self.event_history: list[dict[str, Any]] = []
        self.sessions: list[dict[str, Any]] = []
        self.client: Any = None
        self._last_dev = self.device_code
        # Diisi jembatan Firebase: hanya jembatan "aktif" yang menyimpan data & mengirim aktuator,
        # supaya laptop + Streamlit Cloud yang menyala bersamaan tidak menulis data dobel.
        self.persist_gate: Callable[[], bool] | None = None
        self.on_update: Callable[[str, str], None] | None = None
        # Diisi perekam dataset (halaman Rekam Dataset): menerima setiap telemetry, tidak bergantung persist_gate
        self.on_telemetry: Callable[[str, dict[str, Any]], None] | None = None

        if self.enabled and self.configured():
            self.connect()

    def configured(self) -> bool:
        return (
            bool(self.broker)
            and "ISI_" not in self.broker
            and bool(self.username)
            and "ISI_" not in self.username
        )

    def connect(self) -> None:
        try:
            import paho.mqtt.client as mqtt  # type: ignore
        except ImportError:
            self.conn["last_error"] = "paho-mqtt belum terpasang (pip install paho-mqtt). Mode Simulasi tetap aktif."
            return

        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"focuslamp-api-{int(time.time())}-{secrets.token_hex(3)}",
        )
        client.username_pw_set(self.username, self.password)
        if self.use_tls:
            client.tls_set(tls_version=ssl.PROTOCOL_TLS_CLIENT)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        try:
            client.connect_async(self.broker, self.port, keepalive=60)
            client.loop_start()
            self.client = client
        except Exception as exc:
            self.conn["last_error"] = f"Gagal menyambung MQTT: {exc}"

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        failed = getattr(reason_code, "is_failure", False)
        self.conn["connected"] = not failed
        if failed:
            self.conn["last_error"] = f"MQTT ditolak: {reason_code}"
        else:
            self.conn["last_error"] = None
            self.conn["since"] = datetime.now(WIB).strftime("%H:%M:%S WIB")
            # Subscribe semua perangkat di bawah prefix untuk mendukung multi-user
            client.subscribe(f"{self.topic_prefix}/+/#", qos=1)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.conn["connected"] = False

    def _on_message(self, client, userdata, msg):
        self.handle_message(msg.topic, msg.payload)

    @staticmethod
    def _extract_device_from_topic(topic: str, fallback: str) -> str:
        parts = topic.split("/")
        return parts[-2] if len(parts) >= 2 else fallback

    def _persist(self) -> bool:
        try:
            return self.persist_gate() if self.persist_gate else True
        except Exception:
            return True

    def _notify(self, dev_code: str, kind: str) -> None:
        if self.on_update:
            try:
                self.on_update(dev_code, kind)
            except Exception as exc:
                self.conn["last_error"] = f"Gagal meneruskan data ke Firebase: {exc}"

    def handle_message(self, topic: str, payload: str | bytes) -> dict[str, Any] | None:
        result = self._handle(topic, payload)
        kind = topic.rsplit("/", 1)[-1]
        if kind in ("status", "event", "session", "telemetry"):
            self._notify(self._last_dev, kind)
        return result

    def _handle(self, topic: str, payload: str | bytes) -> dict[str, Any] | None:
        kind = topic.rsplit("/", 1)[-1]
        dev_code = self._extract_device_from_topic(topic, self.device_code)
        try:
            text = payload.decode("utf-8") if isinstance(payload, bytes) else payload
            data = json.loads(text)
        except Exception:
            return None

        now_str = datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S")
        data["_recv_wib"] = now_str
        data["_recv_epoch"] = time.time()
        dev_code = str(data.get("device") or dev_code)
        self._last_dev = dev_code
        persist = self._persist()

        if kind == "status":
            with self.lock:
                self.latest_status[dev_code] = data
            if self.db_service and persist:
                self.db_service.update_device_heartbeat(dev_code, state=data.get("state"), is_demo=data.get("demo"))
            return None

        if kind == "event":
            with self.lock:
                self.event_history.append(data)
                self.event_history = self.event_history[-MAX_BUFFER:]
            return None

        if kind == "session":
            with self.lock:
                self.sessions.append(data)
            if self.db_service and persist:
                self.db_service.save_focus_session(data)
            return None

        if kind == "telemetry":
            if self.on_telemetry:
                try:
                    self.on_telemetry(dev_code, dict(data))
                except Exception as exc:
                    self.conn["last_error"] = f"Perekam dataset gagal: {exc}"
            if self.db_service and persist:
                self.db_service.update_device_heartbeat(dev_code, state=data.get("state"), is_demo=data.get("demo"))

            prediction: dict[str, Any] | None = None
            edge_source = str(data.get("ml_source") or "").strip().lower()
            edge_label = str(data.get("ml_label") or "").strip()

            if edge_source == "edge" and edge_label in ACTUATOR_MAP:
                edge_conf = round(float(data.get("ml_conf", 1.0)), 4)
                features = {
                    "distance_cm": round(float(data.get("distance_cm", 55.0)), 2),
                    "distance_std": round(float(data.get("distance_std", 0.0)), 2),
                    "distance_delta": round(float(data.get("distance_delta", 0.0)), 2),
                    "light_pct": int(round(float(data.get("light_pct", 50.0)))),
                    "dock": bool(data.get("dock", False)),
                }
                prediction = {
                    "label": edge_label,
                    "confidence": edge_conf,
                    "probabilities": {edge_label: edge_conf},
                    "model_name": "Edge Impulse (ESP32)",
                    "actuator": ACTUATOR_MAP[edge_label],
                    "features": features,
                    "timestamp_wib": now_str,
                    "source": "edge_impulse",
                    "device_code": dev_code,
                }
                if self.db_service and persist:
                    self.db_service.save_prediction(
                        device_code=dev_code,
                        predicted_label=prediction["label"],
                        confidence_score=prediction["confidence"],
                        source="edge_impulse",
                        features=features,
                    )
            elif self.ml_service.is_ready:
                try:
                    prediction = self.ml_service.predict(
                        distance_cm=float(data.get("distance_cm", 55.0)),
                        distance_std=float(data.get("distance_std", 0.0)),
                        distance_delta=float(data.get("distance_delta", 0.0)),
                        light_pct=float(data.get("light_pct", 50.0)),
                        dock=bool(data.get("dock", False)),
                    )
                    prediction["timestamp_wib"] = now_str
                    prediction["source"] = "mqtt_live"
                    prediction["device_code"] = dev_code
                    # Trigger aktuator fisik ESP32 hanya saat sesi fokus aktif (jangan bajak IDLE/READY/RESULT)
                    dev_state = str(data.get("state") or "").strip().upper()
                    if persist and dev_state not in INACTIVE_ACTUATOR_STATES:
                        self.send_cmd(
                            {
                                "action": "apply_prediction",
                                "label": prediction["label"],
                                "confidence": prediction["confidence"],
                            },
                            device_code=dev_code,
                        )
                    if self.db_service and persist:
                        self.db_service.save_prediction(
                            device_code=dev_code,
                            predicted_label=prediction["label"],
                            confidence_score=prediction["confidence"],
                            source="mqtt_live",
                            features=prediction["features"],
                        )
                except Exception as exc:
                    self.conn["last_error"] = f"Error inferensi ML: {exc}"

            log_row = {
                "timestamp_wib": now_str,
                "device_code": dev_code,
                "distance_cm": data.get("distance_cm"),
                "distance_std": data.get("distance_std", 0.0),
                "distance_delta": data.get("distance_delta", 0.0),
                "light_pct": data.get("light_pct"),
                "dock": int(bool(data.get("dock", False))),
                "label": prediction["label"] if prediction else data.get("ml_label", "NONE"),
                "confidence": prediction["confidence"] if prediction else data.get("ml_conf", 0.0),
                "source": prediction["source"] if prediction else "mqtt_live",
            }
            with self.lock:
                self.latest_telemetry[dev_code] = data
                if prediction:
                    self.latest_prediction[dev_code] = prediction
                self.prediction_history.append(log_row)
                self.prediction_history = self.prediction_history[-MAX_BUFFER:]
            return prediction

        return None

    def record_simulation_prediction(
        self, prediction: dict[str, Any], user_id: str | None = None, device_code: str = "fl-01"
    ) -> None:
        now_str = datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S")
        feat = prediction["features"]
        pred_copy = dict(prediction, timestamp_wib=now_str, source="simulation", device_code=device_code)
        row = {
            "timestamp_wib": now_str,
            "device_code": device_code,
            "distance_cm": feat["distance_cm"],
            "distance_std": feat["distance_std"],
            "distance_delta": feat["distance_delta"],
            "light_pct": feat["light_pct"],
            "dock": int(bool(feat["dock"])),
            "label": prediction["label"],
            "confidence": prediction["confidence"],
            "source": "simulation",
        }
        with self.lock:
            self.latest_prediction[device_code] = pred_copy
            self.prediction_history.append(row)
            self.prediction_history = self.prediction_history[-MAX_BUFFER:]
        if self.db_service and user_id:
            self.db_service.save_prediction(
                device_code=device_code,
                predicted_label=prediction["label"],
                confidence_score=prediction["confidence"],
                source="simulation",
                features=feat,
                user_id=user_id,
            )

    def send_cmd(self, payload: dict[str, Any], device_code: str | None = None) -> tuple[bool, str]:
        if not self.client or not self.conn["connected"]:
            return False, "MQTT belum tersambung."
        target = (device_code or self.device_code).strip()
        info = self.client.publish(f"{self.topic_prefix}/{target}/cmd", json.dumps(payload), qos=1)
        if getattr(info, "rc", 1) == 0:
            return True, f"Terkirim ke `{target}`: {json.dumps(payload)}"
        return False, f"Gagal kirim perintah (rc={getattr(info, 'rc', '?')})"

    def snapshot(self, device_code: str | None = None) -> dict[str, Any]:
        target = (device_code or self.device_code).strip()
        with self.lock:
            return {
                "conn": dict(self.conn),
                "status": dict(self.latest_status[target]) if target in self.latest_status else None,
                "telemetry": dict(self.latest_telemetry[target]) if target in self.latest_telemetry else None,
                "prediction": dict(self.latest_prediction[target]) if target in self.latest_prediction else None,
                "pred_df": pd.DataFrame(self.prediction_history),
                "event_df": pd.DataFrame(self.event_history),
                "session_df": pd.DataFrame(self.sessions),
            }
