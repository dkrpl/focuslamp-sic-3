# Firmware ESP32 Fisik (Arduino IDE) — FocusLamp Stage 3

Firmware ditargetkan langsung untuk **ESP32 DevKit V1 fisik** memakai **Arduino IDE** sesuai daftar 11 komponen fisik di bawah.

## 1. Persiapan Arduino IDE
1. Pasang board package **esp32 by Espressif Systems** melalui *Boards Manager*, lalu pilih **ESP32 Dev Module**.
2. Pasang 4 library melalui *Library Manager*:
   - `PubSubClient` (Nick O'Leary)
   - `Adafruit NeoPixel`
   - `Adafruit GFX Library`
   - `Adafruit SSD1306`
3. Salin `focuslamp_esp32/secrets.example.h` → `focuslamp_esp32/secrets.h` lalu isi SSID WiFi, password WiFi, dan kredensial EMQX perangkat.
4. Buka `firmware/focuslamp_esp32/focuslamp_esp32.ino` di Arduino IDE dan klik **Upload**.

## 2. Daftar Komponen Fisik & Pinout GPIO

![Rangkaian Breadboard FocusLamp](../docs/images/rangkaian_breadboard_focuslamp.png)

1. **ESP32 DevKit V1** (1)
2. **HC-SR04** (1) — `TRIG` GPIO5, `ECHO` GPIO18 (**wajib pembagi tegangan 5V → 3,3V**, mis. 1 kΩ + 2 kΩ)
3. **LDR 2 kaki + resistor 10 kΩ** (1+1) — pembagi tegangan: 3V3 → LDR → GPIO34 (ADC1) → 10 kΩ → GND; `LDR_BRIGHT_IS_LOW = false`
4. **Sensor Dock HP fisik** (1) — GPIO27 (`INPUT_PULLUP`, aktif LOW)
5. **Push button START hijau & END merah** (2) — GPIO32 & GPIO33
6. **NeoPixel ring 16 LED WS2812** (1) — `DIN` GPIO4 (**wajib adaptor 5V 2A**, kecerahan dibatasi max 200)
7. **OLED SSD1306 128×64 I2C** (1) — `SDA` GPIO21, `SCL` GPIO22 (3,3V, alamat `0x3C`)
8. **Buzzer** (1) — GPIO25 (PWM `tone()`)
9. **LED hijau DOCK + R 220 Ω** (1 + 1) — GPIO26
10. **LED kuning NET + R 220 Ω** (1 + 1) — GPIO13
11. **Kabel jumper penghubung** (~30 sambungan, GND bersama)

## 3. Cara Merekam Dataset Real Sensor (Stage 3)
Panduan lengkap untuk tim ada di **`ml/PANDUAN_ML.md`**. Ringkasnya:
1. Hubungkan ESP32 lewat kabel USB **data**, lalu **tutup Serial Monitor** Arduino IDE (port COM tidak boleh dipakai dua aplikasi).
2. Cari nomor port: `python ml\collect_dataset.py --list-ports`
3. Rekam: `python ml\collect_dataset.py --source serial --port COM5 --samples 30`
4. Tiap ganti orang/kursi, pilih menu **`b`** (kalibrasi jarak duduk normal). Skrip mengirim perintah `baseline` ke ESP32 supaya `distance_delta` sesuai orang tersebut.
5. Skrip mengirim `csv on` (1 baris tiap **2 detik**) dan memberi nama take otomatis (mis. `AWAY-T03`). Target: minimal **3 take per kelas** (disarankan 5) dan minimal 150 baris.

Saat menyala, firmware menampilkan **semua data sensor tiap 1 detik** (baris `[SENSOR]`: jarak, goyangan, perubahan jarak, cahaya mentah & persen, dock, tombol, status, tebakan AI) untuk kalibrasi. Ketik `sensor off` / `sensor on` untuk mematikan/menyalakan.

Perintah Serial yang dikenali firmware: `sensor on` · `sensor off` · `csv on` · `csv off` · `baseline` · `start` · `stop` · `demo` · `normal` · `wifi SSID|PASS` · angka menit (ubah durasi).

## 3b. Siapa yang Menjeda Timer?
Saat sesi berjalan dan prediksi ML masih segar (< 15 detik), **kelas AWAY dari model** yang menentukan pengguna pergi lalu menjeda timer. Bila prediksi tidak tersedia (MQTT/internet putus dan Edge Impulse belum aktif), firmware memakai aturan jarak (`jarak > baseline + 40 cm`) sebagai cadangan agar alat tetap berfungsi. Sumber keputusan tercatat di event `AWAY_START` (`"by":"ml"` / `"by":"jarak"`) dan di rekap sesi (`away_by_ml`).

## 4. Aktivasi Edge Impulse (Setelah Training Model)
Ikuti **`firmware/PANDUAN_EDGE_IMPULSE.md`**. Ringkasnya:
1. Unggah `ml/artifacts/edge_impulse_train.csv` (kategori **Training**) dan `edge_impulse_test.csv` (kategori **Testing**). Datanya sudah dibagi per take, sama seperti Colab, sehingga akurasinya jujur.
2. Impulse: 5 fitur (`distance_cm`, `distance_std`, `distance_delta`, `light_pct`, `dock`) → **Raw Data** → **Classification**.
3. Ekspor **Arduino library (.zip)** → Arduino IDE **Sketch → Include Library → Add .ZIP Library...**
4. Ubah `#define USE_EDGE_IMPULSE 1`, pastikan nama `#include <focuslamp_stage3_inferencing.h>` cocok, pilih **Partition Scheme: Huge APP**, lalu Upload.
5. Saat `USE_EDGE_IMPULSE 1`, firmware memakai mode hibrida: **saat online** menggunakan model utama **Random Forest (Colab)** dari server (`[ML-server]`), dan **saat offline / server tidak merespons > 10 detik** otomatis beralih ke **Edge Impulse di ESP32** (`[ML-edge]`). Begitu koneksi pulih, kontrol otomatis kembali ke Random Forest.

## 5. Hubungan dengan Firebase & Android
Firmware **tetap memakai MQTT (EMQX)**, karena Firebase tidak perlu dipasang di ESP32. Dashboard yang sedang menyala (laptop / Streamlit Cloud) bertindak sebagai **jembatan**: data lampu diteruskan ke Firebase untuk aplikasi Android, dan perintah Mulai/Berhenti dari Android diteruskan ke topik `.../cmd`. Pengaturan akun EMQX: `docs/EMQX_SETUP.md`.

## 6. Uji Logika di Komputer
```bash
g++ -std=c++11 -o test_logic firmware/test/test_logic.cpp && ./test_logic
```
Hasil yang diharapkan: `97 checks passed, 0 failed`.
