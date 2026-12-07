# FocusLamp — Lampu Belajar Cerdas Berbasis Machine Learning

**Samsung Innovation Campus Batch 8 · Stage 3 (AI: Crafting Thoughts for Machines)**
**Team The Matrix · Universitas Nusantara PGRI Kediri**

FocusLamp adalah lampu belajar berbasis ESP32 yang **mengenali kondisi belajar** penggunanya dengan model Machine Learning yang dilatih dari data sensor asli (jarak & gerak, cahaya ruangan, status HP di dock). Hasil prediksinya langsung menggerakkan lampu NeoPixel, layar OLED, buzzer, dan jeda timer sesi fokus, tanpa kamera dan tanpa aturan if-else manual.

| Kelas prediksi | Kondisi | Respons alat |
|---|---|---|
| `OPTIMAL_FOCUS` | Duduk tenang, cahaya cukup, HP di dock | NeoPixel putih stabil |
| `LOW_LIGHT_RISK` | Ruangan terlalu gelap | NeoPixel hangat paling terang + buzzer 1x |
| `DISTRACTED` | Gelisah / HP diangkat | NeoPixel kuning berkedip + buzzer 2x |
| `AWAY` | Meninggalkan meja | NeoPixel merah redup + timer dijeda |

**Fitur utama**
- Dataset sensor asli (direkam lewat **tombol di dashboard** atau USB), training & evaluasi di **Google Colab** (satu algoritma: **Random Forest** scikit-learn, split per take, accuracy/precision/recall/F1/confusion matrix).
- Model mini **Edge Impulse** langsung di ESP32, sehingga lampu tetap menebak kondisi tanpa internet.
- **Dashboard Streamlit**: live monitoring, riwayat & progres, evaluasi model, mode simulasi, panel admin. Berjalan di laptop dan **Streamlit Community Cloud**.
- **Aplikasi Android untuk pengguna** (Kotlin + Jetpack Compose): atur timer (bebas), HP terkunci di aplikasi + Jangan Ganggu selama sesi (start/stop lewat tombol lampu), tautkan lampu dengan **scan QR**, saran per hari, Tanya AI berbahasa sehari-hari.
- **Dashboard web khusus admin/tim**: server penghubung lampu ↔ aplikasi, Live Monitoring + Mode Simulasi, Rekam Dataset, Evaluasi Model, Panel Admin (cetak QR lampu), Tanya AI teknis.
- **Firebase** (paket gratis) sebagai database utama dan penghubung ke Android, dengan aturan keamanan per pengguna.
- **AI Assistant (LLM)** berlapis: Ollama lokal → Gemini → ringkasan otomatis. Jawabannya hanya memakai data yang benar-benar tercatat.

## Arsitektur

![Arsitektur FocusLamp](docs/images/arsitektur_iot_ai.png)

```
ESP32 ⇄ MQTT (EMQX) ⇄ Dashboard Streamlit (= jembatan) ⇄ Firebase ⇄ Aplikasi Android
                          ↑ model dari Google Colab          ↑ model Edge Impulse di ESP32
```

## Rangkaian Hardware (Breadboard)

![Rangkaian Breadboard FocusLamp](docs/images/rangkaian_breadboard_focuslamp.png)

## Struktur folder

```text
SIC-8.3/
├── LANGKAH_LANGKAH.md         ← mulai dari sini (panduan tim lengkap)
├── firmware/                  Arduino IDE: focuslamp_esp32.ino, logika sesi, tes logika
├── ml/                        perekam dataset, training, notebook Colab, model & metrik
├── backend-fastapi/           layanan inti: database (SQLite/Firebase), MQTT, model, AI, jembatan Android
│                              (server FastAPI tidak dipakai; kodenya berjalan di dalam Streamlit)
├── web-streamlit/             dashboard Streamlit (memakai layanan backend-fastapi)
├── android-app/               aplikasi Android (Kotlin + Jetpack Compose + Firebase)
├── firebase/                  aturan keamanan Realtime Database + pengujiannya
└── docs/                      panduan EMQX & Ollama, gambar arsitektur & rangkaian breadboard
```

## Jalankan cepat di laptop (Windows)

```bat
cd /d <folder-proyek>
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r web-streamlit\requirements.txt -r ml\requirements.txt
copy backend-fastapi\.env.example backend-fastapi\.env
web-streamlit\run_dashboard.bat
```

Isi `backend-fastapi\.env` terlebih dulu (minimal `ADMIN_INITIAL_PASSWORD`; MQTT, Firebase, dan AI menyusul sesuai panduan). Tanpa lampu pun dashboard bisa dicoba lewat **Mode Simulasi** di halaman Live Monitoring.

## Panduan

| Topik | File |
|---|---|
| Panduan tim dari awal sampai pengumpulan | [`LANGKAH_LANGKAH.md`](LANGKAH_LANGKAH.md) |
| Rekam dataset & training di Colab | [`ml/PANDUAN_ML.md`](ml/PANDUAN_ML.md) |
| Edge Impulse di ESP32 | [`firmware/PANDUAN_EDGE_IMPULSE.md`](firmware/PANDUAN_EDGE_IMPULSE.md) |
| Firmware & wiring | [`firmware/README.md`](firmware/README.md) |
| Broker MQTT EMQX | [`docs/EMQX_SETUP.md`](docs/EMQX_SETUP.md) |
| Firebase (database utama) | [`firebase/PANDUAN_FIREBASE.md`](firebase/PANDUAN_FIREBASE.md) |
| Deploy ke Streamlit Community Cloud | [`web-streamlit/PANDUAN_DEPLOY.md`](web-streamlit/PANDUAN_DEPLOY.md) |
| Aplikasi Android | [`android-app/README.md`](android-app/README.md) |
| AI lokal dengan Ollama | [`docs/PANDUAN_OLLAMA.md`](docs/PANDUAN_OLLAMA.md) |

## Pengujian otomatis

```bat
jalankan_semua_tes.bat
```

Backend 79 tes, dashboard 10 tes, ML 11 tes. Pengujian lain: `firmware/test` (97 pemeriksaan logika firmware), `firebase/` (`npm test`, 76 skenario aturan keamanan), dan `android-app` (`gradlew test`, 650 pemeriksaan logika inti).

## Keamanan

Kredensial **tidak pernah** ada di repositori: `.env`, `firmware/focuslamp_esp32/secrets.h`, kunci Firebase (`firebase-key.json`), `google-services.json`, dan data lokal (`backend-fastapi/data/`) sudah masuk `.gitignore`. Di Streamlit Cloud, rahasia disimpan di menu **Secrets**. Aplikasi Android tidak menyimpan kredensial MQTT maupun kunci AI.

## Tim

| Nama | Peran |
|---|---|
| Deny Kurniawan | Pembuatan alat (hardware & firmware) |
| Afif Restu Febrian Nur | Mobile developer |
| Imelda Fitriana Dewi | Machine learning engineer |
| Amirotul Syonna | Sistem analis |
