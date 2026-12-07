# Panduan ML FocusLamp — Rekam Data, Training di Colab, Edge Impulse

Panduan ini untuk seluruh tim. Ikuti urutannya dari atas. Tidak perlu paham rumus; yang penting **datanya asli dan rapi**.

> Pastikan model di `ml/artifacts` selalu dilatih dari dataset rekaman sensor asli di `ml/data/dataset_focuslamp_stage3.csv` (bukan data dummy).

---

## Gambaran singkat

| # | Kapan | Alat | Hasil |
|---|---|---|---|
| 1 | Hari rekam | Arduino IDE | Firmware terbaru sudah ada di ESP32 |
| 2 | Hari rekam | VS Code (terminal) | `ml/data/dataset_focuslamp_stage3.csv` berisi data sensor asli |
| 3 | Setelah rekam | Google Colab | Model + grafik evaluasi (`hasil_training_focuslamp.zip`) |
| 4 | Setelah Colab | Edge Impulse (browser) | Model mini untuk ESP32 (library Arduino) |
| 5 | Terakhir | VS Code + GitHub | Dashboard laptop & Streamlit Cloud memakai model baru |

---

## 1. Persiapan (sekali saja, ±15 menit)

**Alat:** ESP32 FocusLamp lengkap (sensor jarak HC-SR04, sensor cahaya LDR, saklar dock HP), kabel USB **data** (bukan kabel cas saja), laptop.

1. Buka Arduino IDE → upload firmware `firmware/focuslamp_esp32/focuslamp_esp32.ino` seperti biasa.
2. **Tutup Serial Monitor Arduino IDE.** Kalau masih terbuka, port USB "dipakai" dan perekam tidak bisa membaca data.
3. Buka folder proyek di VS Code → buka terminal (Ctrl + `) lalu jalankan:

```bat
.venv\Scripts\activate
pip install -r ml\requirements.txt
```

> Kalau folder `.venv` belum ada, buat dulu: `py -3.11 -m venv .venv` (atau `python -m venv .venv`), lalu ulangi dua perintah di atas.

4. Cari nomor port ESP32:

```bat
python ml\collect_dataset.py --list-ports
```

Contoh hasil: `COM5  Silicon Labs CP210x USB to UART Bridge`. Catat nomornya (di contoh ini **COM5**). Kalau kosong: ganti kabel USB, atau pasang driver CP210x / CH340 sesuai chip USB di board ESP32.

---

## 2. Rencana rekaman (baca sebelum mulai)

Ada **4 kondisi (kelas)** yang harus dikenali model:

| Pilihan | Kelas | Skenario yang diperagakan | Tips variasi |
|---|---|---|---|
| 1 | `OPTIMAL_FOCUS` | Duduk tenang menghadap lampu, HP di dock, ruangan cukup terang | Ganti orang, jarak duduk sedikit maju/mundur, siang & malam dengan lampu kamar menyala |
| 2 | `LOW_LIGHT_RISK` | Sama seperti fokus, tapi **ruangan gelap** (lampu kamar dimatikan / tirai ditutup) | Gelap total & remang-remang; jangan arahkan senter ke sensor cahaya |
| 3 | `DISTRACTED` | Gelisah: maju-mundur, menoleh, bersandar, **atau HP diangkat dari dock** | Separuh take dengan gerakan, separuh take HP diangkat sambil main HP |
| 4 | `AWAY` | **Tidak ada orang** di depan meja | Kursi didorong masuk, kursi kosong, HP ada/tidak di dock |

**Target minimal** (perekam akan mengingatkan bila kurang):
- Setiap kelas **minimal 3 take**, disarankan **5 take**.
- Total **minimal 150 baris**, disarankan 400–600 baris.
- 1 take = satu kali rekam tanpa berhenti. Disarankan **30 baris per take (±1 menit)**.

**Kunci data yang bagus — variasi.** Setiap take sebaiknya berbeda dari take sebelumnya: orangnya bergantian (4 anggota tim), posisi kursi, jam (siang/malam), dan cahaya. Model yang hanya melihat satu orang di satu kondisi akan "bingung" ketika dipakai orang lain.

**Pembagian kerja usulan (4 orang):**

| Orang | Kelas yang diperagakan | Take |
|---|---|---|
| A | OPTIMAL_FOCUS + LOW_LIGHT_RISK | 2 + 2 |
| B | OPTIMAL_FOCUS + DISTRACTED | 2 + 2 |
| C | LOW_LIGHT_RISK + DISTRACTED | 2 + 2 |
| D | AWAY (semua) + 1 take tiap kelas lain | 5 + 3 |

Satu orang lagi (bergantian) menjadi operator laptop: menekan ENTER dan mengawasi angka yang muncul.

---

## 3. Merekam dataset (hari rekam)

### Cara A — tombol di dashboard (paling mudah, tanpa terminal & tanpa kabel USB)

Syarat: lampu menyala dan **LED kuning menyala terus** (sudah tersambung internet), dashboard berjalan, login sebagai **admin**.

1. Buka menu **Admin → Rekam Dataset**. Kartu sensor di halaman itu harus bergerak (jarak, cahaya, dock).
2. **Kalibrasi** (setiap ganti orang/kursi): orang duduk di posisi belajar normal → klik **Kalibrasi sekarang** → tunggu ±10 detik sampai muncul *Patokan jarak duduk*.
3. Pilih **kondisi** (Fokus Optimal / Cahaya Kurang / Terganggu / Meninggalkan Meja). Petunjuk peragaan muncul di bawahnya.
4. Peragakan kondisinya **dulu**, lalu klik **Mulai rekam**. Tahan sampai bar penuh (30 baris ≈ 1,5 menit; lampu mengirim 1 baris tiap 3 detik, mode `demo` tiap 2 detik).
5. Data tersimpan otomatis ke `ml\data\dataset_focuslamp_stage3.csv` dengan nama rekaman, contoh `OPTIMAL_FOCUS-T03`. Kartu di atas menunjukkan kondisi mana yang masih kurang.
6. Salah rekam? Bagian **Kelola data → Hapus rekaman yang salah** (file lama otomatis dicadangkan ke `dataset_focuslamp_stage3.bak.csv`).
7. Setelah semua kartu hijau, klik **Unduh dataset CSV** untuk diunggah ke Colab.

> Format file sama persis dengan Cara B, jadi kedua cara boleh dicampur dalam satu dataset.
> Kalau dashboard berjalan di Streamlit Cloud, file di server bisa hilang saat aplikasi tidur: **unduh CSV** setiap selesai sesi rekam. Paling aman merekam dari dashboard di laptop.

### Cara B — terminal lewat kabel USB

Jalankan perekam (ganti `COM5` dengan port kalian):

```bat
python ml\collect_dataset.py --source serial --port COM5 --samples 30
```

Layar akan menampilkan ringkasan dataset dan menu:

```
  [1] OPTIMAL_FOCUS  — Duduk tenang di depan meja, HP di dock, cahaya ruangan memadai
  [2] LOW_LIGHT_RISK — ...
  [3] DISTRACTED     — ...
  [4] AWAY           — ...
  [b] Kalibrasi jarak duduk normal (lakukan sekali di awal & tiap ganti orang/kursi)
  [q] Selesai & keluar
```

**Urutan setiap kali ganti orang:**
1. Ketik **`b`** → orang duduk di posisi belajar normal → tekan ENTER. Lampu mencatat "jarak duduk normal" orang itu, supaya fitur "bergeser dari posisi normal" terbaca benar.
2. Ketik nomor kelas (mis. `1`) → ENTER untuk jumlah sampel bawaan.
3. Peragakan skenarionya **dulu**, baru tekan ENTER. Tahan skenario sampai hitungan selesai (`[30/30]`).
4. Data otomatis tersimpan beserta nama take, contoh `OPTIMAL_FOCUS-T03`.
5. Ulangi untuk kelas/orang berikutnya. Ketik `q` bila selesai.

Setiap baris yang muncul berbentuk `dist=56.3cm std=0.8 light=72% dock=1`. Perhatikan:
- **Fokus / gelap:** `dist` stabil, `std` kecil, `dock=1`.
- **Gelap:** `light` jauh lebih rendah dibanding take fokus.
- **Gelisah:** `std` lebih besar, atau `dock=0` saat HP diangkat.
- **Pergi:** `dist` besar atau melompat-lompat.

Kalau angka terlihat aneh (mis. `dist=0` terus), hentikan (Ctrl+C), cek kabel sensor, lalu rekam ulang take itu.

**Salah merekam satu take?** Buka CSV di Excel/VS Code, hapus semua baris dengan `take_id` tersebut, simpan. Jangan mengubah angka lain.

**Cek progres kapan saja:**

```bat
python ml\collect_dataset.py --summary
```

**Simpan cadangan** setelah selesai: salin `ml\data\dataset_focuslamp_stage3.csv` ke Google Drive tim.

> Opsi lain (bila lampu tidak bisa dicolok USB): `python ml\collect_dataset.py --source mqtt --device fl-01` membaca data lewat internet memakai pengaturan MQTT di `backend-fastapi\.env`. Cara USB lebih stabil, jadi utamakan USB.

---

## 4. Training di Google Colab (±10 menit)

**Algoritma yang dipakai: Random Forest saja.** Random Forest berisi banyak *pohon keputusan* kecil. Tiap pohon menebak kondisi dari data sensor, lalu tebakan terbanyak menjadi hasil akhir (voting). Dipilih karena cocok untuk data tabel sensor yang sedikit, tahan data berisik, tidak perlu banyak penyetelan, dan bisa menunjukkan sensor mana yang paling berpengaruh.

1. Buka [colab.research.google.com](https://colab.research.google.com) → **File → Upload notebook** → pilih `ml/FocusLamp_Training_Colab.ipynb`.
2. **Runtime → Run all.**
3. Saat sel upload meminta file, pilih **dua** file dari laptop:
   - `ml\train_stage3.py`
   - `ml\data\dataset_focuslamp_stage3.csv`
4. Tunggu sampai selesai. Notebook menjalankan tahap **Collect → Clean → Label → Split → Training → Evaluasi → Export** dan menampilkan:
   - jumlah baris & take per kelas,
   - grafik sebaran sensor per kelas,
   - hasil model **Random Forest** (satu-satunya algoritma yang dipakai),
   - accuracy, precision, recall, F1, dan confusion matrix,
   - fitur yang paling berpengaruh,
   - contoh prediksi.
5. Di akhir, browser mengunduh **`hasil_training_focuslamp.zip`**.
6. Isi sel **Insight** dengan 3–5 poin evaluasi hasil training (contoh pertanyaannya sudah ada di sel tersebut).
7. Simpan notebook yang sudah dijalankan: **File → Save a copy in Drive**, lalu bagikan linknya ke tim.

**Kenapa data dibagi "per take"?** Baris yang direkam berurutan dalam satu take mirip sekali. Kalau diacak per baris, model seperti "mengintip contekan" dan akurasinya terlihat terlalu tinggi. Dengan membagi per take, nilai yang keluar lebih jujur. Ini juga alasan setiap kelas butuh minimal 3 take.

**Wajar kalau akurasinya tidak 100%.** Angka 80–95% dengan data asli itu normal dan malah meyakinkan. Kalau satu kelas sering tertukar, tambah 1–2 take untuk kelas itu dengan variasi baru, lalu jalankan ulang Colab.

---

## 5. Memasang model baru ke dashboard

1. Ekstrak `hasil_training_focuslamp.zip` ke folder `ml\artifacts\` (timpa file lama).
2. **Dashboard laptop:** tutup lalu jalankan ulang `web-streamlit\run_dashboard.bat`. Atau login sebagai admin → **Panel Admin → Muat ulang model ML**.
3. Buka halaman **Evaluasi Model**. Peringatan kuning *"Model ini masih DUMMY"* harus sudah **hilang**.
4. **Dashboard online (Streamlit Cloud):** commit & push folder `ml/artifacts` ke GitHub (dibahas di panduan deploy). Streamlit Cloud ikut memakai model baru.

> Dataset CSV **boleh** ikut di-push ke GitHub (tidak berisi data pribadi), sehingga juri bisa melihat data aslinya.

---

## 6. Edge Impulse — model mini di dalam ESP32 (±45 menit)

Tujuannya: lampu bisa menebak kondisi **sendiri** walau internet putus. Panduan lengkap langkah demi langkah ada di **`firmware/PANDUAN_EDGE_IMPULSE.md`**.

Yang perlu diingat:
- Pakai dua file hasil Colab: **`edge_impulse_train.csv`** (kategori *Training*) dan **`edge_impulse_test.csv`** (kategori *Testing*). **Jangan** memakai *Automatically split*. Pembagian otomatis mengacak per baris sehingga akurasinya tampak terlalu tinggi; dua file ini sudah dibagi per take, sama seperti Colab.
- Nama project Edge Impulse harus **`focuslamp_stage3`**.
- Edge Impulse versi gratis tidak menyediakan Random Forest, jadi di sana dipakai **neural network kecil**. Anggap ini "versi mini untuk alat": algoritma utama proyek tetap Random Forest, Edge Impulse hanya cadangan saat offline.
- Kalau waktu mepet, Edge Impulse boleh dilewati. Lampu tetap memakai model Random Forest dari Colab lewat dashboard.

---

## 7. Kalau ada masalah

| Gejala | Penyebab umum | Solusi |
|---|---|---|
| `could not open port 'COM5'` / *Access is denied* | Serial Monitor Arduino masih terbuka, atau port salah | Tutup Serial Monitor, cek ulang dengan `--list-ports` |
| Menunggu terus, tidak ada baris yang muncul | Firmware lama (belum mendukung `csv on`) | Upload ulang firmware terbaru, lalu jalankan perekam lagi |
| `dist` selalu 0 atau 400 | Kabel sensor jarak longgar / terbalik | Cek pin TRIG/ECHO dan catu daya 5V sensor |
| `light` selalu 0% atau 100% | Kabel LDR / resistor | Cek rangkaian LDR, tutup sensor dengan tangan untuk tes |
| `dock` tidak pernah berubah | Saklar dock | Tes tekan saklar, cek kabel |
| Colab: `train_stage3.py belum di-upload` | File `.py` belum ikut dipilih | Jalankan ulang sel upload, pilih 2 file sekaligus (tahan Ctrl) |
| Colab: metode split tertulis *acak per baris – PERHATIAN* | Ada kelas yang take-nya kurang dari 2–3 | Rekam take tambahan untuk kelas itu, lalu ulangi Colab (angka dari split acak tidak akurat untuk evaluasi) |
| Dashboard: model gagal dimuat setelah diganti | Versi scikit-learn berbeda | Jangan hapus sel pertama Colab (versi 1.9.0), ulangi training |
| Masih muncul peringatan DUMMY | Zip diekstrak ke folder yang salah | Pastikan `focus_classifier.joblib` ada langsung di `ml\artifacts\` |

**Aturan penting:** jangan pernah mengarang atau mengedit angka sensor. Kalau data kurang, rekam lagi. Data asli yang akurasinya 85% jauh lebih berharga daripada data buatan yang 100%.
