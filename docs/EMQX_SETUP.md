# Panduan EMQX Serverless (broker MQTT lampu)

Lampu ESP32 mengirim data dan menerima perintah lewat **MQTT** di EMQX Serverless (gratis, tanpa kartu kredit). Dashboard (laptop atau Streamlit Cloud) tersambung ke EMQX sebagai **jembatan**, lalu meneruskan data ke Firebase untuk aplikasi Android.

```
ESP32 ⇄ EMQX (MQTT, TLS 8883) ⇄ Dashboard/jembatan ⇄ Firebase ⇄ Android
```

## 1. Buat deployment

1. Masuk ke [EMQX Cloud](https://www.emqx.com/en/cloud) → pilih **Serverless**.
2. Catat **Address** (contoh: `xxxxxxxx.ala.asia-southeast1.emqxsl.com`) dan port TLS **`8883`**.
3. Unduh **CA Certificate** dari halaman Overview. Isinya sudah dipasang di `firmware/focuslamp_esp32/emqx_root_ca.h`; ganti hanya bila EMQX memberi sertifikat baru.

## 2. Buat dua akun terpisah (Access Control → Authentication)

| Akun | Contoh username | Dipakai di | Topik |
|---|---|---|---|
| **Server / jembatan** | `focuslamp_dashboard` | `backend-fastapi/.env` (laptop) **dan** Secrets Streamlit Cloud | subscribe `sic8/focuslamp/+/#`, publish `sic8/focuslamp/<kode>/cmd` |
| **Perangkat ESP32** | `focuslamp_fl01` | `firmware/focuslamp_esp32/secrets.h` | publish `sic8/focuslamp/fl-01/{status,telemetry,event,session}`, subscribe `sic8/focuslamp/fl-01/cmd` |

- Laptop dan Streamlit Cloud **boleh memakai akun server yang sama secara bersamaan**. Masing-masing otomatis memakai *client ID* unik, jadi tidak saling memutus.
- Jembatan berlangganan `sic8/focuslamp/+/#` (`+` = semua kode lampu), supaya lampu kedua (mis. `fl-02`) langsung ikut terbaca. Kalau kamu memasang aturan **Authorization (ACL)** di EMQX, pastikan akun server diizinkan untuk pola ini.
- Password kedua akun **rahasia**: jangan di-commit ke GitHub atau dibagikan.

## 3. Cek dengan MQTTX (opsional)

- Protocol `mqtts://`, Host `<Address EMQX>`, Port `8883`.
- Login sebagai akun server → subscribe `sic8/focuslamp/#` → nyalakan lampu. Data `telemetry` muncul tiap 2–3 detik.

## 4. Pengaturan di proyek

| Lokasi | Isi |
|---|---|
| `backend-fastapi/.env` | `MQTT_BROKER_HOST`, `MQTT_BROKER_PORT=8883`, `MQTT_USE_TLS=true`, `MQTT_USERNAME`, `MQTT_PASSWORD` (akun **server**) |
| Streamlit Cloud → Secrets | sama dengan `.env` (otomatis lewat `python web-streamlit\buat_secrets.py`) |
| `firmware/focuslamp_esp32/secrets.h` | `MQTT_BROKER_HOST`, `MQTT_DEVICE_USER`, `MQTT_DEVICE_PASS` (akun **perangkat**), WiFi 2,4 GHz |
