# Backend FastAPI (tidak dipakai) — FocusLamp Stage 3

> **Stage 3 tidak memakai server FastAPI.** Sesuai aturan (hanya Streamlit + Google Colab), dashboard cukup dijalankan dengan
> `web-streamlit\run_dashboard.bat`: kode layanan di folder ini (database, MQTT, model ML, AI) berjalan **di dalam Streamlit**.
> `run_backend.bat` dan penjelasan di bawah disimpan untuk Stage 4 bila nanti server terpisah diizinkan.
> Folder ini tetap dipakai sebagai tempat file `.env` dan kode inti.

Server pusat FocusLamp. **Hanya komponen ini** yang tersambung ke MQTT EMQX, memuat model
scikit-learn, menyimpan database, dan memanggil LLM. Dashboard Streamlit dan aplikasi Android
cukup memanggil REST API ini.

```text
ESP32 ──MQTT──► FastAPI (:8000) ──► model ML 4 kelas ──► apply_prediction ke ESP32
                   │  ├─ SQLite / MySQL (akun, lampu, sesi, prediksi, chat)
                   │  └─ Ollama :11434 (utama) → Gemini (cadangan) → jawaban lokal
                   ├──► Streamlit (:8501)
                   └──► Android (http://IP-laptop:8000)
```

## Menjalankan (Windows, dari folder `SIC-8.3`)

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r backend-fastapi\requirements.txt
copy backend-fastapi\.env.example backend-fastapi\.env
REM isi .env (JWT_SECRET, ADMIN_INITIAL_PASSWORD, EMQX) lalu:
backend-fastapi\run_backend.bat
```

Buka **http://127.0.0.1:8000/docs** untuk mencoba semua endpoint (klik *Authorize*, tempel token dari `/auth/login`).

Supaya HP bisa mengakses: laptop dan HP di WiFi yang sama, lalu izinkan Python di Windows Firewall
(muncul otomatis saat pertama kali dijalankan → centang *Private networks*).

## Daftar endpoint

| Kelompok | Endpoint | Keterangan |
|---|---|---|
| Sistem | `GET /health` | Status DB, MQTT, model, LLM (tanpa login) |
| Akun | `POST /auth/register`, `POST /auth/login`, `GET/PUT /me` | Token JWT (Bearer) |
| Perangkat | `GET /devices`, `POST /devices/claim`, `DELETE /devices/{kode}` | Pairing pakai kode dari admin |
| Live | `GET /devices/{kode}/live` | Sensor + prediksi terbaru, `online`, `in_session` (Focus Shield) |
| Live | `GET /devices/{kode}/events` | Event lampu, termasuk `AWAY_START` dengan `by: ml/jarak` |
| Kendali | `POST /devices/{kode}/session` | `start`, `stop`, `set_duration`, `set_mode` |
| Riwayat | `GET /sessions`, `POST /sessions/{id}/reflection`, `GET /literacy`, `GET /predictions` | Data milik akun sendiri |
| Statistik | `GET /stats/weekly`, `GET /recommendation`, `GET /recommendation/preview` | 7 hari, streak, badge, saran durasi |
| Model ML | `GET /model/metrics`, `GET /model/images/{nama}.png`, `POST /predict` | `/predict` = Mode Simulasi |
| AI | `POST /assistant/chat`, `GET /assistant/history`, `GET /assistant/context`, `GET /assistant/status` | Konteks dari data nyata (grounded) |
| Admin | `/admin/overview`, `/admin/users`, `/admin/devices`, `/admin/audit`, `/admin/export/sessions.csv`, `/admin/model/reload`, `/admin/sync` | Hanya role admin |

## Pengujian

```bat
backend-fastapi\run_tests.bat
```

29 tes: alur API (login, isolasi pemilik lampu, MQTT → prediksi → sesi, Edge Impulse, simulasi,
AI Ollama → Gemini → fallback, admin/RBAC) dan layanan inti (DB, ML, MQTT, LLM, analitik).

## Keamanan

- Kredensial hanya di `backend-fastapi/.env` (masuk `.gitignore`). Aplikasi Android **tidak** menyimpan kredensial EMQX atau API key.
- Password di-hash bcrypt; token JWT kedaluwarsa (default 72 jam); akun yang dinonaktifkan admin langsung ditolak.
- Mode Simulasi dicatat di perangkat virtual `sim-<username>` sehingga tidak menimpa data lampu asli.
