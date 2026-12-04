# Dashboard Streamlit — FocusLamp Stage 3

Dashboard utama Stage 3 (alat sesuai kelas: **Streamlit + Colab**).

## Dua mode menjalankan

| Mode | Cara | Kapan dipakai |
|---|---|---|
| **local** (bawaan) | cukup `web-streamlit\run_dashboard.bat` | Stage 3: database, model ML, jembatan MQTT, dan AI berjalan **di dalam Streamlit** |
| **remote** (tidak dipakai) | `backend-fastapi\run_backend.bat` lalu dashboard dengan `API_MODE=remote` di `web-streamlit\.env` | Tidak dipakai di Stage 3; disimpan bila nanti butuh server FastAPI terpisah (mis. Stage 4) |

Kedua mode memakai kode layanan yang sama di folder `backend-fastapi` dan database yang sama
(`backend-fastapi\data`), jadi akun dan riwayat tidak berubah saat berganti mode.

> Jalankan **salah satu** mode saja. Jika FastAPI dan Streamlit mode local menyala bersamaan,
> keduanya tersambung ke MQTT dan setiap data lampu akan tercatat dua kali.

Kredensial (EMQX, Gemini, password admin) tetap diisi di **satu tempat**: `backend-fastapi\.env`.

## Menjalankan (Windows, dari folder `SIC-8.3`)

```bat
.venv\Scripts\activate
pip install -r web-streamlit\requirements.txt
web-streamlit\run_dashboard.bat
```

Buka http://localhost:8501.

## Halaman

| Halaman | Isi |
|---|---|
| Masuk | **Khusus admin.** Akun pengguna biasa diarahkan ke aplikasi Android (pendaftaran pengguna ada di aplikasi) |
| Live Monitoring | Pilih lampu mana saja, cincin menyala sesuai prediksi, prediksi + keyakinan 4 kelas, respons aktuator, 5 nilai sensor real-time, grafik, event, tombol Mulai/Berhenti, **Mode Simulasi** (tanpa MQTT) |
| Riwayat & Progres | Fokus hari ini vs target, streak, Focus Score, grafik 7 hari, saran durasi, badge, tabel sesi + CSV, refleksi |
| Evaluasi Model | Akurasi, F1, confusion matrix, skor per kondisi (Random Forest), sensor paling berpengaruh (tanda DUMMY bila belum data asli) |
| Perangkat & Profil | Semua lampu + siapa yang memakainya, mode demo, profil admin |
| Panel Admin | Pengguna, perangkat (**daftarkan lampu + stiker QR siap cetak**, buat QR baru), audit log, ekspor anonim, muat ulang model |
| Tanya AI | Tombol chat melayang; untuk admin jawabannya teknis (nama sensor, angka, keyakinan model) |

## Pengujian

`web-streamlit\run_tests.bat` — 9 tes: klien API, setiap halaman (termasuk Rekam Dataset), dan mode local (tanpa server FastAPI).
