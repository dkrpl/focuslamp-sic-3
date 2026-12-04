"""Klien data FocusLamp.

Dua mode (diatur `API_MODE` di web-streamlit/.env):
- local  (bawaan): layanan FocusLamp (database, model ML, MQTT, AI) berjalan DI DALAM proses Streamlit.
          Cukup `streamlit run app.py` — sesuai alat yang diajarkan (Streamlit + Colab).
- remote: Streamlit memanggil server FastAPI terpisah di `API_BASE_URL` (untuk Android/Stage 4).
Kedua mode memakai kode layanan yang sama di folder backend-fastapi, jadi hasilnya identik.
"""
from __future__ import annotations

import os
from typing import Any

import httpx


# Hanya untuk pengujian otomatis: transport httpx pengganti (mis. TestClient FastAPI)
DEFAULT_TRANSPORT: httpx.BaseTransport | None = None
# Mode local: klien yang memanggil aplikasi FocusLamp di dalam proses (diisi local_backend.py)
LOCAL_CLIENT: httpx.Client | None = None


class ApiError(Exception):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.message = message
        self.status = status


class FocusApi:
    def __init__(self, base_url: str | None = None, token: str | None = None, timeout: float = 10.0,
                 transport: httpx.BaseTransport | None = None):
        self.base_url = (base_url or os.environ.get("API_BASE_URL", "http://127.0.0.1:8000")).rstrip("/")
        self.token = token
        self.timeout = timeout
        self.transport = transport or DEFAULT_TRANSPORT

    # ---------- inti ----------
    def _request(self, method: str, path: str, *, timeout: float | None = None, raw: bool = False, **kw) -> Any:
        headers = kw.pop("headers", {})
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        local = LOCAL_CLIENT if (self.transport is None and LOCAL_CLIENT is not None) else None
        try:
            if local is not None:
                r = local.request(method, path, headers=headers, **kw)
            else:
                with httpx.Client(base_url=self.base_url, timeout=timeout or self.timeout, transport=self.transport) as c:
                    r = c.request(method, path, headers=headers, **kw)
        except httpx.TimeoutException:
            raise ApiError("Server FocusLamp terlalu lama merespons. Coba lagi sebentar.")
        except httpx.HTTPError:
            raise ApiError(f"Tidak bisa menghubungi server FocusLamp di {self.base_url}. Pastikan backend FastAPI sudah jalan "
                           "(atau pakai API_MODE=local).")
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail", r.text)
            except Exception:
                detail = r.text
            if isinstance(detail, list):  # error validasi FastAPI
                detail = "; ".join(str(d.get("msg", d)) for d in detail)
            raise ApiError(str(detail), r.status_code)
        if raw:
            return r.content
        return r.json() if r.content else None

    def get(self, path: str, **kw) -> Any:
        return self._request("GET", path, **kw)

    def post(self, path: str, json: dict | None = None, **kw) -> Any:
        return self._request("POST", path, json=json or {}, **kw)

    # ---------- akun ----------
    def health(self) -> dict:
        return self.get("/health", timeout=4)

    def login(self, identifier: str, password: str) -> dict:
        data = self.post("/auth/login", {"identifier": identifier, "password": password})
        self.token = data["access_token"]
        return data

    def register(self, email: str, username: str, password: str, full_name: str) -> dict:
        return self.post("/auth/register", {"email": email, "username": username, "password": password, "full_name": full_name})

    def me(self) -> dict:
        return self.get("/me")

    def update_me(self, full_name: str, daily_goal_min: int, new_password: str = "") -> dict:
        return self._request("PUT", "/me", json={"full_name": full_name, "daily_goal_min": daily_goal_min, "new_password": new_password})

    # ---------- perangkat ----------
    def devices(self) -> list[dict]:
        return self.get("/devices")

    def claim(self, device_code: str, claim_secret: str, name: str = "") -> dict:
        return self.post("/devices/claim", {"device_code": device_code, "claim_secret": claim_secret, "name": name})

    def unclaim(self, device_code: str) -> dict:
        return self._request("DELETE", f"/devices/{device_code}")

    def live(self, device_code: str) -> dict:
        return self.get(f"/devices/{device_code}/live", timeout=5)

    def events(self, device_code: str, limit: int = 20) -> list[dict]:
        return self.get(f"/devices/{device_code}/events", params={"limit": limit}, timeout=5)

    def session_cmd(self, device_code: str, action: str, duration_min: float | None = None, demo: bool | None = None) -> dict:
        body: dict[str, Any] = {"action": action}
        if duration_min is not None:
            body["duration_min"] = duration_min
        if demo is not None:
            body["demo"] = demo
        return self.post(f"/devices/{device_code}/session", body)

    # ---------- data ----------
    def sessions(self, limit: int = 200) -> list[dict]:
        return self.get("/sessions", params={"limit": limit})

    def reflection(self, session_id: str, **body) -> dict:
        return self.post(f"/sessions/{session_id}/reflection", body)

    def literacy(self) -> list[dict]:
        return self.get("/literacy")

    def predictions(self, limit: int = 200, device_code: str | None = None) -> list[dict]:
        params: dict[str, Any] = {"limit": limit}
        if device_code:
            params["device_code"] = device_code
        return self.get("/predictions", params=params, timeout=5)

    def stats_weekly(self) -> dict:
        return self.get("/stats/weekly")

    def recommendation(self, preview: bool = False) -> dict:
        return self.get("/recommendation/preview" if preview else "/recommendation", timeout=20)

    # ---------- model ----------
    def model_metrics(self) -> dict:
        return self.get("/model/metrics")

    def predict(self, **features) -> dict:
        return self.post("/predict", features)

    # ---------- AI ----------
    def assistant_status(self) -> dict:
        return self.get("/assistant/status", timeout=6)

    def assistant_context(self, device_code: str | None = None) -> dict:
        return self.get("/assistant/context", params={"device_code": device_code} if device_code else None)

    def chat(self, question: str, device_code: str | None = None) -> dict:
        # LLM lokal butuh waktu lebih lama, jadi batas waktunya dilonggarkan
        return self.post("/assistant/chat", {"question": question, "device_code": device_code}, timeout=90)

    def chat_history(self, limit: int = 30) -> list[dict]:
        return self.get("/assistant/history", params={"limit": limit})

    # ---------- admin ----------
    def admin_overview(self) -> dict:
        return self.get("/admin/overview")

    def admin_users(self) -> list[dict]:
        return self.get("/admin/users")

    def admin_update_user(self, user_id: str, is_active: bool | None = None, role: str | None = None) -> dict:
        body = {k: v for k, v in {"is_active": is_active, "role": role}.items() if v is not None}
        return self._request("PATCH", f"/admin/users/{user_id}", json=body)

    def admin_devices(self) -> list[dict]:
        return self.get("/admin/devices")

    def admin_register_device(self, device_code: str, name: str = "") -> dict:
        return self.post("/admin/devices", {"device_code": device_code, "name": name})

    def admin_new_pairing(self, device_code: str) -> dict:
        """Kode pairing + QR baru untuk ditempel di bawah lampu (kode lama tidak berlaku lagi)."""
        return self.post(f"/admin/devices/{device_code}/pairing")

    def admin_unclaim(self, device_code: str) -> dict:
        return self.post(f"/admin/devices/{device_code}/unclaim")

    def admin_audit(self, limit: int = 100) -> list[dict]:
        return self.get("/admin/audit", params={"limit": limit})

    def admin_export_csv(self) -> bytes:
        return self._request("GET", "/admin/export/sessions.csv", raw=True)

    def admin_reload_model(self) -> dict:
        return self.post("/admin/model/reload")

    def admin_sync(self) -> dict:
        return self.post("/admin/sync")

    # ---------- rekam dataset (admin) ----------
    def dataset_summary(self) -> dict:
        return self.get("/dataset/summary")

    def recorder_status(self, device_code: str) -> dict:
        return self.get(f"/dataset/recorder/{device_code}", timeout=5)

    def recorder_calibrate(self, device_code: str) -> dict:
        return self.post(f"/dataset/recorder/{device_code}/calibrate")

    def recorder_start(self, device_code: str, label: str, samples: int) -> dict:
        return self.post(f"/dataset/recorder/{device_code}/start", {"label": label, "samples": samples})

    def recorder_cancel(self, device_code: str) -> dict:
        return self.post(f"/dataset/recorder/{device_code}/cancel")

    def dataset_delete_take(self, take_id: str) -> dict:
        return self.post("/dataset/takes/delete", {"take_id": take_id})

    def dataset_csv(self) -> bytes:
        return self._request("GET", "/dataset/csv", raw=True)
