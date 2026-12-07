# Panduan Deploy FocusLamp ke Streamlit Community Cloud (gratis)

Hasil akhir: dashboard bisa dibuka dari mana saja lewat link seperti `https://focuslamp-sic8.streamlit.app`, termasuk oleh juri dan dari HP, tanpa laptop menyala.

Waktu: ±45 menit untuk pertama kali. Update berikutnya cukup 2 menit (`git push`).

---

## Sebelum mulai (wajib sudah beres)

- [ ] **Firebase sudah aktif** sesuai `firebase\PANDUAN_FIREBASE.md`, dan `python backend-fastapi\cek_firebase.py` menampilkan **SEMUA BERES**.
- [ ] **Dashboard di laptop sudah jalan dalam mode Firebase.** Sidebar menunjukkan *Database: Firebase*, dan akun admin bisa login.
- [ ] Punya akun **GitHub** ([github.com](https://github.com)).
- [ ] **Git for Windows** terpasang ([git-scm.com](https://git-scm.com/download/win)). Cek di terminal: `git --version`.

> Model ML boleh masih DUMMY saat deploy pertama. Setelah training Colab selesai, cukup lakukan Bagian 7 (update).

### Cara kerja singkat

```
GitHub (kode, tanpa rahasia) ──► Streamlit Cloud (menjalankan app.py) ──► Firebase (data) + EMQX (lampu) + Gemini (AI)
                                        ▲ rahasia diambil dari kotak "Secrets", bukan dari GitHub
```

Di Cloud tidak ada file `.env`. Semua rahasia ditempel di kotak **Secrets** Streamlit Cloud, yang hanya bisa dilihat pemilik aplikasi.

---

## Bagian 1 — Ambil kunci Gemini (AI di Cloud)

Ollama hanya jalan di laptop. Di Cloud, Tanya AI memakai **Gemini** (gratis, ada batas pemakaian harian).

1. Buka [aistudio.google.com/apikey](https://aistudio.google.com/apikey) → login akun Google → **Create API key**.
2. Salin kuncinya, lalu tempel di `backend-fastapi\.env`:
   ```ini
   GEMINI_API_KEY=(kunci dari AI Studio)
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```
3. `LLM_PROVIDER` di laptop **biarkan** `ollama`. Laptop tetap memakai Ollama dulu, lalu Gemini sebagai cadangan. Untuk Cloud, skrip di Bagian 4 otomatis mengubahnya menjadi `gemini`.

> Kunci Gemini termasuk rahasia: jangan dibagikan atau di-commit ke GitHub.

---

## Bagian 2 — Jadikan folder proyek repo Git

Buka **Command Prompt** (bukan PowerShell, supaya perintahnya sama persis), lalu:

```bat
cd /d <folder-proyek>
git init -b main
git config user.name "Nama Kamu"
git config user.email "email-github-kamu@contoh.com"
```

### 2a. CEK RAHASIA, sebelum apa pun di-commit

```bat
git check-ignore -v backend-fastapi/.env backend-fastapi/firebase-key.json web-streamlit/.env backend-fastapi/data/focuslamp_local.db
```

Setiap file yang ada harus muncul di hasilnya, berarti **diabaikan Git** (aman). File yang memang belum ada boleh tidak muncul.

**Kalau ada file rahasia yang tidak muncul, BERHENTI** dan jangan lanjut ke langkah berikutnya.

### 2b. Masukkan file & periksa daftarnya

```bat
git add .
git status
```

Baca daftar hijau yang muncul. **Tidak boleh ada:**
- `.env` (selain `.env.example`)
- `firebase-key.json`
- `secrets.h`
- `focuslamp_local.db`
- `secrets_streamlit_cloud.toml`
- folder `.venv`, `_backup`, `_to_delete`

**Harus ada:**
- `.streamlit/config.toml` (yang di root)
- `web-streamlit/app.py`
- `ml/artifacts/focus_classifier.joblib`
- `firebase/database.rules.json`

Pindai sekali lagi apakah ada kunci API yang terselip di kode:

```bat
git grep --cached -n -E "AIza[0-9A-Za-z_-]{20,}|BEGIN PRIVATE KEY"
```

Hasil harus **kosong**, yaitu tidak ada teks yang muncul sama sekali.

### 2c. Commit pertama

```bat
git commit -m "FocusLamp Stage 3: dashboard Streamlit, layanan inti, ML, Firebase"
```

---

## Bagian 3 — Unggah ke GitHub

1. Buka [github.com/new](https://github.com/new).
2. *Repository name*: `focuslamp-sic8`.
3. Pilih **Public**. Juri bisa membuka kodenya, dan Streamlit Cloud gratis paling mudah dengan repo publik. Aman, karena rahasia sudah dicek di Bagian 2.
4. **Jangan** centang *Add a README*, *.gitignore*, atau *license*, karena repo harus kosong.
5. **Create repository**, lalu di Command Prompt (ganti `USERNAME`):

```bat
git remote add origin https://github.com/USERNAME/focuslamp-sic8.git
git push -u origin main
```

Jendela login GitHub akan muncul. Pilih **Sign in with your browser** → izinkan. Setelah selesai, muat ulang halaman repo di GitHub: semua folder harus terlihat.

---

## Bagian 4 — Buat isi Secrets otomatis

Di Command Prompt (folder `SIC-8.3`, venv aktif):

```bat
.venv\Scripts\activate
python web-streamlit\buat_secrets.py
```

Hasilnya file `backend-fastapi\data\secrets_streamlit_cloud.toml`, berisi pengaturan dari `.env` ditambah kunci Firebase. Format Secrets sudah dirapikan, dan ada beberapa pengaturan khusus Cloud:
- `DB_BACKEND = "firebase"`
- `LLM_PROVIDER = "gemini"`
- `BRIDGE_NAME = "Streamlit Cloud"`
- `JWT_SECRET` dibuat otomatis kalau di `.env` masih kosong.

Kalau muncul **[PERINGATAN] Belum diisi …**, lengkapi `.env` lalu jalankan ulang skripnya.

---

## Bagian 5 — Deploy di Streamlit Community Cloud

1. Buka [share.streamlit.io](https://share.streamlit.io) → **Continue with GitHub** → izinkan akses (*Authorize*).
2. Klik **Create app** → **Deploy a public app from GitHub**.
3. Isi:

   | Kolom | Isi |
   |---|---|
   | Repository | `USERNAME/focuslamp-sic8` |
   | Branch | `main` |
   | Main file path | `web-streamlit/app.py` |
   | App URL | `focuslamp-sic8` (atau nama lain yang masih tersedia) |

4. Klik **Advanced settings**:
   - **Python version: 3.12** (biasanya sudah terpilih sebagai bawaan; pastikan bukan versi lain, karena model ML diuji di 3.12).
   - **Secrets:** buka `secrets_streamlit_cloud.toml` di Notepad → Ctrl+A → Ctrl+C → tempel ke kotak Secrets.
   - **Save**.
5. Klik **Deploy**. Pemasangan pertama butuh ±5–10 menit karena semua library dipasang dulu. Progresnya terlihat di panel log sebelah kanan.
6. **Hapus file** `backend-fastapi\data\secrets_streamlit_cloud.toml` dari laptop, karena isinya sudah tersimpan di Streamlit Cloud.

---

## Bagian 6 — Tes link online

Buka link aplikasimu, lalu centang satu per satu:

- [ ] Halaman masuk tampil dengan warna hijau-teal FocusLamp, dan di bawah form tertulis **Server tersambung · model ML siap**.
- [ ] Login dengan akun **admin** yang sama dengan di laptop (dashboard khusus admin). Akun tersimpan di Firebase.
- [ ] Sidebar **Status Sistem**:
  - *Database: Firebase*, titik hijau.
  - *Jembatan Android*: **aktif**, atau **cadangan** kalau dashboard laptop juga sedang menyala (itu normal).
  - *MQTT tersambung*.
  - *Model … siap*.
  - *AI: Gemini…*.
- [ ] Nyalakan lampu → halaman **Live Monitoring** menampilkan data sensor dan prediksi yang bergerak.
- [ ] **Tanya AI** (tombol kanan bawah) menjawab, dan sumber jawabannya Gemini.
- [ ] Login dengan akun pengguna biasa → muncul pesan "Dashboard khusus admin, pakai aplikasi Android".
- [ ] Buka link di **HP**, karena tampilan mobile harus rapi.
- [ ] Panel Admin → keterangan Database menunjukkan *Firebase Realtime Database*.

Simpan linknya dan isi juga `REPO_URL` di `web-streamlit\.env`. Ikon di halaman masuk akan mengarah ke link itu; untuk Cloud, ulangi Bagian 4 lalu tempel ulang Secrets.

---

## Bagian 7 — Update setelah ada perubahan

Contohnya model baru dari Colab, perbaikan kode, atau firmware Tahap F:

```bat
cd /d <folder-proyek>
git add .
git status
git commit -m "Ganti model ML dengan hasil training data asli"
git push
```

Seperti Bagian 2b, cek `git status` setiap kali sebelum commit: tidak boleh ada file rahasia. Streamlit Cloud otomatis memperbarui aplikasi ±1–2 menit setelah `git push`. Kalau tidak berubah, buka aplikasi → **Manage app** (pojok kanan bawah) → ⋮ → **Reboot app**.

Mengubah Secrets: [share.streamlit.io](https://share.streamlit.io) → ⋮ di samping aplikasi → **Settings** → **Secrets** → edit → **Save**. Aplikasi menyala ulang sendiri.

---

## Bagian 8 — Persiapan hari demo

- **Bangunkan aplikasi 30–60 menit sebelum demo.** Streamlit Cloud gratis "tertidur" kalau tidak dibuka sekitar 12 jam. Saat tertidur muncul tombol **Yes, get this app back up!**: klik, lalu tunggu ±1 menit.
- Selama aplikasi tertidur, **jembatan Android ikut mati**. Buka link dulu sebelum mendemokan Android.
- **Jangan `git push` saat demo**, karena aplikasi akan menyala ulang di tengah presentasi.
- **Cadangan:** siapkan laptop dengan `web-streamlit\run_dashboard.bat` dan hotspot HP sendiri. Laptop dan Cloud boleh menyala bersamaan; salah satunya otomatis menjadi jembatan cadangan.
- Data aman walau Cloud menyala ulang, karena semuanya ada di Firebase, bukan di server Cloud.

---

## Kalau ada masalah

Log lengkap: buka aplikasi → **Manage app** (pojok kanan bawah, hanya terlihat oleh pemilik).

| Gejala | Penyebab & solusi |
|---|---|
| Build gagal: `No matching distribution … scikit-learn==1.9.0` | Versi Python bukan 3.12. Ganti di Settings bila pilihannya ada; kalau tidak ada, hapus aplikasi (⋮ → Delete) lalu deploy ulang dengan **Python 3.12** (link bisa dipakai lagi) |
| `ModuleNotFoundError` | Ada file yang belum ter-push. Cek `git status`, lalu commit & push lagi |
| Sidebar: *Database: SQLite lokal* | Secrets Firebase salah atau kurang. Buka Panel Admin: keterangan Database menyebut alasannya (*Firebase gagal: …*). Ulangi Bagian 4 & tempel ulang Secrets |
| *MQTT belum tersambung* | Cek `MQTT_*` di Secrets sama dengan `.env` laptop yang berhasil. Pastikan akun EMQX untuk server masih aktif |
| Tanya AI menjawab ringkas tanpa Gemini | `GEMINI_API_KEY` kosong/salah, atau kuota harian habis. Lihat log di Manage app |
| Warna tampilan polos (bukan teal) | `.streamlit/config.toml` di root belum ter-push |
| Setiap aplikasi menyala ulang, semua orang harus login lagi | `JWT_SECRET` tidak ada di Secrets. Jalankan ulang Bagian 4 |
| *Jembatan Android: cadangan* padahal laptop mati | Tunggu ±30 detik. Jembatan cadangan otomatis mengambil alih |
| Rahasia terlanjur ter-push ke GitHub | Anggap bocor: **ganti** kunci itu (Firebase: buat kunci baru & hapus yang lama; Gemini: hapus & buat baru; EMQX: ganti password). Menghapus file dari GitHub saja **tidak cukup** |

---

## Sumber resmi

- [Deploy your app on Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
- [File organization (config.toml di root, working directory = root repo)](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/file-organization)
- [Secrets management](https://docs.streamlit.io/develop/concepts/connections/secrets-management)
- [Status & batasan Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/status)
- [Daftar model Gemini](https://ai.google.dev/gemini-api/docs/models)
