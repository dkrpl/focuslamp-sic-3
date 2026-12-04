# Langkah-Langkah FocusLamp Stage 3

Panduan induk untuk seluruh anggota Team The Matrix. Setiap langkah merujuk ke panduan rinci di folder masing-masing. Semua perintah dijalankan dari **Command Prompt** atau terminal VS Code, di folder:

```bat
cd /d <folder-proyek>
.venv\Scripts\activate
```

---

## Ringkasan Komponen Siap Pakai

| Bagian | Status | Lokasi |
|---|---|---|
| Firmware ESP32: 5 fitur sensor, mode rekam dataset, aktuator dipicu prediksi ML, jeda timer oleh kelas AWAY, dukungan Edge Impulse | ✅ siap upload | `firmware/` |
| Perekam dataset per take + kalibrasi jarak duduk | ✅ | Dashboard **Rekam Dataset** atau `ml/collect_dataset.py` |
| Training Random Forest di Colab, split per take, 4 metrik + confusion matrix, ekspor Edge Impulse latih/uji | ✅ | `ml/FocusLamp_Training_Colab.ipynb` |
| Dashboard Streamlit: login, live, riwayat, evaluasi model, mode simulasi, Tanya AI, admin | ✅ | `web-streamlit/` |
| Layanan inti (database SQLite/Firebase, MQTT, model, AI berlapis, jembatan Android) | ✅ | `backend-fastapi/` |
| Aturan keamanan Firebase | ✅ teruji 76 skenario | `firebase/` |
| Aplikasi Android untuk pengguna (timer bebas, kunci layar, scan QR, saran per hari) | ✅ kode siap, build di Android Studio | `android-app/` |
| Pengujian otomatis | ✅ lulus | `jalankan_semua_tes.bat` |

---

## Langkah 0 — Pasang aplikasi (sekali)

1. **Python 3.12** (centang *Add python.exe to PATH*), **VS Code**, dan **Git for Windows**.
2. **Arduino IDE 2**:
   - *Boards Manager* → **esp32 by Espressif Systems**.
   - *Library Manager* → **PubSubClient**, **Adafruit NeoPixel**, **Adafruit GFX Library**, **Adafruit SSD1306**.
3. Driver **CP210x** atau **CH340** bila port COM ESP32 tidak muncul.
4. (Untuk Android) **Android Studio** versi terbaru.

## Langkah 1 — Siapkan Python (sekali)

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r web-streamlit\requirements.txt -r ml\requirements.txt
jalankan_semua_tes.bat
```

Hasil yang diharapkan: **79 passed**, **9 passed**, **11 passed**. Setiap membuka terminal baru, jalankan dulu `.venv\Scripts\activate`.

## Langkah 2 — Kredensial (jangan di-upload ke GitHub)

1. Broker MQTT: buat **2 akun** (server & perangkat) sesuai [`docs/EMQX_SETUP.md`](docs/EMQX_SETUP.md).
2. Server/dashboard:
   ```bat
   copy backend-fastapi\.env.example backend-fastapi\.env
   ```
   Lewati perintah ini bila `.env` sudah ada. Isi minimal `ADMIN_INITIAL_PASSWORD` dan `MQTT_*` (akun **server**).
3. Firmware:
   ```bat
   copy firmware\focuslamp_esp32\secrets.example.h firmware\focuslamp_esp32\secrets.h
   ```
   Isi WiFi **2,4 GHz** dan akun **perangkat** EMQX.

## Langkah 3 — Rekam dataset asli (±1 jam)

Ikuti [`ml/PANDUAN_ML.md`](ml/PANDUAN_ML.md) bagian 1–3. Ringkasnya:

- **Cara termudah:** jalankan dashboard, login admin, buka **Admin → Rekam Dataset**. Klik **Kalibrasi sekarang** tiap ganti orang, pilih kondisi, peragakan, lalu klik **Mulai rekam**. Tanpa terminal dan tanpa kabel USB.
- Cara lewat USB (alternatif):
  ```bat
  python ml\collect_dataset.py --list-ports
  python ml\collect_dataset.py --source serial --port COM5 --samples 30
  ```
  Tutup Serial Monitor Arduino dulu, dan ketik `b` tiap ganti orang/kursi untuk kalibrasi.
- Target: 4 kelas × **5 take**, minimal 150 baris.
- Cadangkan `ml\data\dataset_focuslamp_stage3.csv` ke Google Drive tim.

## Langkah 4 — Training di Google Colab

Ikuti [`ml/PANDUAN_ML.md`](ml/PANDUAN_ML.md) bagian 4–5:
1. Upload notebook `ml\FocusLamp_Training_Colab.ipynb` ke Colab → **Run all** → upload `ml\train_stage3.py` dan dataset CSV.
2. Ekstrak `hasil_training_focuslamp.zip` ke `ml\artifacts\` (timpa).
3. Jalankan ulang dashboard. Halaman **Evaluasi Model** tidak boleh lagi menampilkan peringatan DUMMY.
4. Isi sel **Insight** di notebook dan simpan salinan notebook di Google Drive.

### Langkah 4b — Edge Impulse (sangat disarankan)

Ikuti [`firmware/PANDUAN_EDGE_IMPULSE.md`](firmware/PANDUAN_EDGE_IMPULSE.md). Pakai `edge_impulse_train.csv` (Training) dan `edge_impulse_test.csv` (Testing), dan beri nama project **`focuslamp_stage3`**. Kalau waktu mepet, boleh dilewati; lampu tetap memakai model Colab lewat server.

## Langkah 5 — Firebase (database utama & penghubung Android)

Ikuti [`firebase/PANDUAN_FIREBASE.md`](firebase/PANDUAN_FIREBASE.md) (Langkah 1–10), lalu cek:

```bat
python backend-fastapi\cek_firebase.py
```

Harus muncul **SEMUA BERES**. Akun di SQLite lama tidak ikut pindah, jadi setiap anggota daftar ulang **di aplikasi Android**. Jangan lupa Publish ulang `firebase\database.rules.json` setiap kali file itu berubah.

## Langkah 6 — AI Assistant

- Laptop: pasang Ollama dan `qwen2.5:3b` sesuai [`docs/PANDUAN_OLLAMA.md`](docs/PANDUAN_OLLAMA.md).
- Kunci Gemini (untuk Cloud dan cadangan): [aistudio.google.com/apikey](https://aistudio.google.com/apikey) → `GEMINI_API_KEY` di `backend-fastapi\.env`.

## Langkah 7 — Dashboard daring (Streamlit Community Cloud)

Ikuti [`web-streamlit/PANDUAN_DEPLOY.md`](web-streamlit/PANDUAN_DEPLOY.md): repo GitHub (dengan **cek rahasia** sebelum commit) → `python web-streamlit\buat_secrets.py` → deploy → tes link. Setiap ada perubahan (misalnya model baru), cukup `git push`.

## Langkah 8 — Aplikasi Android

Ikuti [`android-app/README.md`](android-app/README.md): daftarkan aplikasi di Firebase (`id.thematrix.focuslamp`) → `google-services.json` ke `android-app\app\` → buka folder `android-app` di Android Studio → Run ke HP.

## Langkah 9 — Uji gabungan

1. Upload firmware dari `firmware\focuslamp_esp32\` (setelah `secrets.h` diisi). Untuk pengujian cepat, ketik `demo` di Serial Monitor (sesi 2 menit; ketik `normal` untuk kembali).
2. Jalankan `web-streamlit\run_dashboard.bat`. Sidebar harus menunjukkan *Database: Firebase*, *MQTT tersambung*, dan *Jembatan Android aktif*.
3. Dashboard (login admin) → **Panel Admin → Perangkat → Buat QR baru** untuk `fl-01` → unduh, cetak, tempel di bawah lampu.
4. Di aplikasi Android: **Scan QR lampu** → taruh HP di dock dalam 2 menit → **Mulai Sesi Fokus** → atur timer → **Siap** → taruh HP di dock → tekan **START** di lampu. Prediksi ML hanya menggerakkan lampu **saat sesi berjalan**.
5. Verifikasi fungsi end-to-end:
   - NeoPixel + OLED merespons seluruh 4 kelas prediksi;
   - Serial Monitor mencetak `[ML-server] Prediksi -> ...` atau `[ML-edge] ...`;
   - Dashboard Live Monitoring & Riwayat memperbarui data secara real-time;
   - Aplikasi Android (Beranda, Live, Tanya AI) tersinkronisasi lewat Firebase;
   - `jalankan_semua_tes.bat` lulus tanpa error.
6. **Tanya AI**: ajukan pertanyaan untuk memastikan AI merespons dengan konteks data sesi yang tercatat.

## Langkah 10 — Cek akhir sistem

- [ ] `ml\artifacts\metrics.json` berisi `"is_real_sensor_data": true`, dan tidak ada grafik bertanda `[DATA DUMMY]`.
- [ ] `ml\data\dataset_focuslamp_stage3.csv` ada (≥ 150 baris, 4 label).
- [ ] `git status` bersih dari `.env`, `secrets.h`, `firebase-key.json`, `google-services.json`.

## Masalah yang sering muncul

| Gejala | Solusi |
|---|---|
| `Access is denied` / port sibuk saat merekam | Tutup Serial Monitor Arduino IDE |
| LED NET berkedip **lambat** | WiFi belum tersambung: cek SSID/password, harus 2,4 GHz |
| LED NET berkedip **cepat** | WiFi OK tetapi MQTT gagal: cek host & akun perangkat di `secrets.h` |
| Sidebar: *MQTT belum tersambung* | Cek `MQTT_*` (akun server) di `backend-fastapi\.env` |
| Sidebar: *Database: SQLite lokal* padahal sudah diatur Firebase | Jalankan `python backend-fastapi\cek_firebase.py` |
| Lampu tidak merespons prediksi | Sesi belum dimulai: taruh HP di dock, klik Mulai |
| Halaman Evaluasi Model masih DUMMY | Ulangi Langkah 4 (ekstrak zip ke `ml\artifacts\`) |
| Model dari Colab gagal dibaca | Pastikan sel pertama Colab (scikit-learn 1.7.2) dijalankan |
| Android: tombol Mulai abu-abu | Baca keterangan di bawah tombol; biasanya jembatan (dashboard) belum menyala |
| Lupa password admin | Mode Firebase: Firebase Console → Authentication → reset password. Mode SQLite: password = `ADMIN_INITIAL_PASSWORD` saat dashboard pertama kali dijalankan; bila waktu itu kosong, lihat `backend-fastapi\data\ADMIN_PASSWORD_AWAL.txt` |
