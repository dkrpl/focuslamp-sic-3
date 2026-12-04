# Panduan Edge Impulse — Model AI Langsung di ESP32

Tujuannya: lampu bisa **menebak kondisi belajar sendiri**, tanpa server dan tanpa internet. Model scikit-learn dari Colab tetap ada sebagai pembanding dan cadangan.

Waktu: ±45 menit (termasuk compile pertama yang lama).

**Syarat:** training Colab dengan **data asli** sudah selesai (`ml\PANDUAN_ML.md` bagian 4–5), sehingga di `ml\artifacts\` ada:

| File                      | Dipakai untuk                                |
| ------------------------- | -------------------------------------------- |
| `edge_impulse_train.csv`  | data **latih** di Edge Impulse               |
| `edge_impulse_test.csv`   | data **uji** di Edge Impulse                 |
| `edge_impulse_upload.csv` | seluruh data (cadangan, tidak wajib dipakai) |

> **Kenapa dua file, bukan satu?** Kalau satu file diunggah lalu dibagi otomatis, Edge Impulse mengacak **per baris**. Baris berurutan dalam satu take sangat mirip, jadi "kembarannya" bisa masuk ke data latih dan data uji sekaligus, dan akurasinya tampak terlalu tinggi. Dua file ini dibagi **per take**, persis sama dengan Colab, sehingga angka keduanya jujur dan bisa dibandingkan secara adil.

---

## Langkah 1 — Buat project

1. Buka [studio.edgeimpulse.com](https://studio.edgeimpulse.com), lalu daftar atau masuk (gratis).
2. **Create new project** → nama persis: **` `**.
   Nama ini menentukan nama library hasil ekspor (`focuslamp_stage3_inferencing.h`), dan nama itulah yang dipanggil firmware.

## Langkah 2 — Atur cara membaca CSV (CSV Wizard)

1. Menu **Data acquisition** → tab **CSV Wizard**.
2. Pilih `edge_impulse_train.csv` → **Upload file**.
3. Cek pratinjau: pemisah koma, ada baris judul → **Looks good, next**.
4. Saat ditanya apakah datanya **time-series**: pilih **Tidak / No**. Setiap baris adalah satu sampel yang berdiri sendiri, bukan rekaman bergelombang.
5. Kolom **label** = `label`. Kolom nilai (values) = `distance_cm`, `distance_std`, `distance_delta`, `light_pct`, `dock`. Urutannya harus tetap seperti ini, karena ESP32 memasukkan data dengan urutan yang sama.
6. Lanjutkan sampai **Finish wizard**.

> Nama tombol di Edge Impulse kadang berubah sedikit. Yang penting: _bukan time-series_, label = `label`, dan 5 kolom nilai dengan urutan di atas.

## Langkah 3 — Unggah data latih & uji

1. **Data acquisition** → **Upload data**.
2. Pilih `edge_impulse_train.csv` → kategori **Training** (jangan _Automatically split_) → **Upload**.
3. Ulangi untuk `edge_impulse_test.csv` → kategori **Testing** → **Upload**.
4. Cek di halaman Data acquisition: semua 4 kelas ada di _Training_ dan _Test_.

## Langkah 4 — Susun impulse

1. **Impulse design → Create impulse**.
2. Blok input akan otomatis mengenali **5 fitur** dari CSV.
3. **Add a processing block** → **Raw Data**.
4. **Add a learning block** → **Classification**.
5. **Save Impulse**.

## Langkah 5 — Latih model

1. Menu **Raw data** → **Save parameters** → **Generate features**. Periksa _Feature explorer_; titik-titik tiap kelas sebaiknya terlihat berkelompok.
2. Menu **Classifier** → biarkan pengaturan bawaan → **Save & train**.
3. Screenshot **akurasi** dan **confusion matrix** (data validasi).

## Langkah 6 — Uji dengan data uji per take

1. Menu **Model testing** → **Classify all**.
2. Screenshot akurasi dan confusion matrix-nya. **Angka inilah yang dibandingkan** dengan akurasi Random Forest di Colab.

Contoh tabel perbandingan:

| Model                                           | Tempat berjalan | Akurasi data uji (per take) |
| ----------------------------------------------- | --------------- | --------------------------- |
| Random Forest (Colab, model utama)              | Dashboard       | …%                          |
| Edge Impulse (neural network kecil, versi mini) | ESP32 langsung  | …%                          |

Wajar kalau Edge Impulse sedikit lebih rendah: modelnya harus muat di memori ESP32 yang kecil.

## Langkah 7 — Ekspor ke Arduino

1. Menu **Deployment** → cari **Arduino library**.
2. Optimasi biarkan bawaan (_Quantized (int8)_ bila ditawarkan, karena lebih kecil dan cepat di ESP32) → **Build**.
3. File `.zip` terunduh, misalnya `ei-focuslamp_stage3-arduino-1.0.1.zip`.

## Langkah 8 — Pasang ke ESP32

1. Arduino IDE → **Sketch → Include Library → Add .ZIP Library…** → pilih zip tadi.
2. Buka `firmware\focuslamp_esp32\focuslamp_esp32.ino`, lalu cari baris berikut dan ubah `0` menjadi `1`:
   ```cpp
   #define USE_EDGE_IMPULSE 1
   ```
3. Pastikan baris `#include <focuslamp_stage3_inferencing.h>` sama dengan nama header library. Cek di **File → Examples → (nama library)**, atau lihat nama file `*_inferencing.h` di dalam zip.
4. **Tools → Partition Scheme → Huge APP (3MB No OTA/1MB SPIFFS)**. Model dan library butuh ruang lebih besar dari bawaan.
5. **Upload**. Compile pertama bisa **5–15 menit**, karena library Edge Impulse besar. Itu normal.

## Langkah 9 — Buktikan modelnya jalan di ESP32

1. Buka **Serial Monitor** (115200). Setiap kali kondisi yang ditebak **berubah**, muncul baris seperti di bawah (ESP32 menebak tiap 1 detik, tapi hanya mencetak saat hasilnya berganti):
   ```
   [ML-edge] Prediksi -> OPTIMAL_FOCUS (conf=0.91)
   ```
   Coba gerakkan tangan di depan sensor atau tutup sensor cahaya supaya kondisinya berubah.
2. Dashboard → **Live Monitoring**: sumber prediksi tertulis **Edge Impulse di ESP32**. Di aplikasi Android juga.
3. **Uji tanpa internet:** matikan WiFi/hotspot, lalu tinggalkan meja saat sesi berjalan. Timer tetap dijeda oleh model di ESP32.

Saat `USE_EDGE_IMPULSE 1`, ESP32 **mengutamakan prediksinya sendiri**, dan server tidak menimpanya.

---

## Kalau ada masalah

| Gejala                                                      | Solusi                                                                                                      |
| ----------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `fatal error: focuslamp_stage3_inferencing.h: No such file` | Nama header berbeda. Samakan baris `#include` dengan nama file `*_inferencing.h` di library                 |
| `Sketch too big` / `text section exceeds available space`   | Langkah 8 poin 4: Partition Scheme **Huge APP**                                                             |
| Compile sangat lama / laptop macet                          | Normal untuk compile pertama. Tutup aplikasi lain. Compile berikutnya lebih cepat                           |
| ESP32 restart terus setelah upload                          | Kembalikan `USE_EDGE_IMPULSE 0`, upload, lalu laporkan pesan di Serial Monitor                              |
| Prediksi selalu satu kelas yang sama                        | Data latih kurang bervariasi. Tambah take (ganti orang/cahaya), latih ulang Colab, ulangi dari Langkah 3    |
| Akurasi Edge Impulse jauh di atas Colab                     | Kemungkinan data diunggah dengan _Automatically split_. Hapus data, ulangi Langkah 3 dengan file train/test |

**Jalan aman bila waktu mepet:** biarkan `USE_EDGE_IMPULSE 0`. Lampu tetap memakai model scikit-learn lewat server, dan semua fitur lain tetap berjalan. Edge Impulse adalah nilai tambah, bukan syarat agar alat berfungsi.

## Sumber resmi

- [Edge Impulse — CSV Wizard](https://docs.edgeimpulse.com/studio/projects/data-acquisition/csv-wizard)
- [Edge Impulse — Tabular data](https://docs.edgeimpulse.com/studio/projects/data-acquisition/dataset/tabular-data)
