# Panduan Firebase FocusLamp (paket gratis Spark)

Firebase menjadi **database utama** FocusLamp. Satu akun bisa dipakai di dashboard web (Streamlit) **dan** aplikasi Android, dan datanya sama di keduanya.

Waktu: ±20 menit. Cukup satu orang (sebaiknya pemegang laptop demo).

> **Rahasia — jangan sampai bocor:** file kunci `firebase-key.json`, isi `.env`, dan Web API Key.
> Jangan di-commit ke GitHub atau dibagikan ke publik.

---

## Cara kerjanya (tanpa istilah teknis)

```
Lampu ESP32 ──MQTT──► Dashboard Streamlit (jembatan) ──► Firebase ◄── Aplikasi Android
                          ▲ baca cepat dari salinan lokal        (membaca & mengirim perintah)
```

- **Firebase Authentication** menyimpan akun dan memeriksa password. Server FocusLamp tidak pernah menyimpan password.
- **Firebase Realtime Database** menyimpan profil, lampu, riwayat sesi, prediksi ML, catatan bacaan, dan chat Tanya AI.
- Dashboard menyimpan **salinan** database di memori, jadi halaman tetap cepat dan kuota unduhan gratis tidak cepat habis. Perubahan dari Android masuk ke salinan itu otomatis dalam hitungan detik.
- Kalau internet sempat putus, data yang belum terkirim disimpan sementara di antrean, lalu dikirim lagi lewat **Panel Admin → Sinkronkan data tertunda**.
- **Aturan keamanan** (`firebase/database.rules.json`) memastikan pengguna Android hanya bisa melihat dan mengubah data miliknya sendiri. Riwayat sesi tidak bisa dipalsukan dari aplikasi.

---

## Langkah 1 — Buat project

1. Buka [console.firebase.google.com](https://console.firebase.google.com) dengan akun Google tim.
2. **Create a project** → nama: `focuslamp-sic8` (boleh lain) → Google Analytics boleh **dimatikan** → **Create project**.
3. Paket otomatis **Spark (gratis)**. **Jangan** upgrade ke Blaze. Proyek ini tidak butuh kartu kredit.

## Langkah 2 — Aktifkan login Email/Password

1. Menu kiri: **Build → Authentication → Get started**.
2. Tab **Sign-in method** → pilih **Email/Password** → nyalakan sakelar pertama (*Email/Password*) → **Save**.
   Sakelar kedua (*Email link*) biarkan mati.

## Langkah 3 — Buat Realtime Database

1. Menu kiri: **Build → Realtime Database → Create Database**.
2. Lokasi: **Singapore (asia-southeast1)**, paling dekat dengan Indonesia.
3. Pilih **Start in locked mode** → **Enable**.
4. Salin alamat yang muncul di atas tabel data, contoh:
   `https://focuslamp-sic8-default-rtdb.asia-southeast1.firebasedatabase.app`

## Langkah 4 — Pasang aturan keamanan

1. Masih di Realtime Database, buka tab **Rules**.
2. Hapus semua isinya, lalu tempelkan **seluruh** isi file `firebase/database.rules.json`.
3. Klik **Publish**.

> Aturan ini sudah diuji dengan 76 skenario (lihat `firebase/rules.test.js`), misalnya: pengguna lain tidak bisa membaca data Andi, aplikasi tidak bisa memalsukan riwayat sesi, dan pengguna tidak bisa menjadikan dirinya admin.

## Langkah 5 — Ambil Web API Key

1. Klik ikon ⚙️ di samping *Project Overview* → **Project settings** → tab **General**.
2. Salin **Web API Key**.
   Kalau tulisannya belum muncul, pastikan Langkah 2 sudah dilakukan, lalu muat ulang halaman.

## Langkah 6 — Unduh kunci akun layanan (RAHASIA)

1. **Project settings** → tab **Service accounts** → **Firebase Admin SDK** → **Generate new private key** → **Generate key**.
2. File `.json` terunduh. Ganti namanya menjadi **`firebase-key.json`**, lalu pindahkan ke:
   `backend-fastapi\firebase-key.json` (di dalam folder proyek)
3. File ini sudah otomatis diabaikan Git (`.gitignore`). Simpan cadangannya di tempat pribadi, bukan di grup.

## Langkah 7 — Isi `backend-fastapi\.env`

Buka `backend-fastapi\.env`, lalu ubah atau tambahkan baris berikut (contoh lengkap ada di `.env.example`):

```ini
DB_BACKEND=firebase
FIREBASE_DATABASE_URL=https://focuslamp-sic8-default-rtdb.asia-southeast1.firebasedatabase.app
FIREBASE_WEB_API_KEY=(tempel Web API Key dari Langkah 5)
FIREBASE_SERVICE_ACCOUNT_FILE=firebase-key.json
BRIDGE_NAME=Laptop Demo

# WAJIB diisi sendiri: password admin pertama yang akan dibuat di Firebase
ADMIN_INITIAL_PASSWORD=(password kuat pilihan tim)
```

## Langkah 8 — Pasang library & cek koneksi

Di terminal VS Code (folder `SIC-8.3`):

```bat
.venv\Scripts\activate
pip install -r web-streamlit\requirements.txt
python backend-fastapi\cek_firebase.py
```

Hasil yang diharapkan: enam baris `[OK]` dan tulisan **SEMUA BERES**. Kalau ada `[GAGAL]`, ikuti saran yang muncul di bawahnya.

## Langkah 9 — Jalankan dashboard

```bat
web-streamlit\run_dashboard.bat
```

- Saat pertama menyala, akun **admin** (dari `.env`) dan lampu **fl-01** otomatis dibuat di Firebase.
- Sidebar dashboard harus menunjukkan **Database: Firebase** dengan titik hijau.
- Akun lama di SQLite **tidak** ikut pindah, jadi daftar ulang akun anggota tim lewat halaman Daftar, lalu tautkan lampu lagi (kode pairing `FL01-PAIR`).
  File SQLite lama tidak dihapus. Kalau perlu kembali, cukup ubah `DB_BACKEND=sqlite`.

## Langkah 10 — Cek di Firebase Console

- **Authentication → Users**: akun admin dan akun yang baru didaftarkan muncul. Kolom password tidak pernah terlihat, dan memang begitu seharusnya.
- **Realtime Database → Data**: ada `users`, `usernames`, `devices`, dan setelah sesi fokus berjalan muncul `sessions` serta `predictions`.

---

## Jembatan lampu ↔ Android

Lampu ESP32 tetap mengirim data lewat MQTT. Dashboard yang sedang menyala berperan sebagai **jembatan**: data lampu diteruskan ke Firebase, dan perintah dari Android diteruskan ke lampu.

- Di `.env` (laptop) atau Secrets (Streamlit Cloud), beri nama jembatan, misalnya `BRIDGE_NAME=Laptop Demo` atau `BRIDGE_NAME=Streamlit Cloud`. Nama ini tampil di aplikasi Android.
- Laptop dan Streamlit Cloud **boleh menyala bersamaan**. Hanya satu yang aktif menulis data (yang lebih dulu menyala), sedangkan yang lain menjadi cadangan. Data tidak dobel dan perintah ke lampu tidak terkirim dua kali.
- Kalau jembatan aktif dimatikan dengan rapi, cadangan langsung mengambil alih. Kalau mati mendadak (laptop tertutup, Streamlit Cloud tertidur), cadangan mengambil alih paling lama ±30 detik kemudian.
- Sidebar dashboard menunjukkan **Jembatan Android aktif** atau **cadangan**.
- Perintah dari Android yang lebih tua dari 2 menit (misalnya dikirim saat semua jembatan mati) **tidak dijalankan**, supaya lampu tidak tiba-tiba menyala sendiri. Android mendapat pesan "Perintah kedaluwarsa".

> Saat demo: buka dashboard (laptop atau Streamlit Cloud) **sebelum** memakai Android, lalu pastikan sidebar menunjukkan *Jembatan Android aktif*.

### Kontrak data untuk aplikasi Android (dipakai di Tahap E)

| Lokasi | Android | Isi |
|---|---|---|
| `users/{uid}` | baca; ubah `full_name`, `daily_goal_min` | profil akun |
| `user_devices/{uid}` | baca | daftar kode lampu milik akun |
| `devices/{kode}` | baca (pemilik) | nama lampu, status terakhir |
| `live/{kode}` | dengarkan realtime | format sama dengan `/devices/{kode}/live` di web, ditambah `updated_at_ms`, `bridge`, `recent_events` |
| `cmd/{kode}/{id}` | tulis baru | `{action: start/stop/set_duration/set_mode, duration_min?, demo?, by: uid, ts: waktu ms}` |
| `cmd_result/{kode}/{id}` | dengarkan | `{ok, message, action, done_ms}` |
| `bridge/status` | dengarkan | `{online, name, mqtt_connected, last_seen_ms, stale_after_sec}`. Anggap mati bila `last_seen_ms` lebih tua dari `stale_after_sec` |
| `sessions/{uid}` | baca; isi `user_end_tag`, `user_end_note` | riwayat sesi |
| `predictions/{kode}` | baca (pakai `limitToLast`) | hasil model ML terbaru |
| `chat/{uid}`, `literacy/{uid}` | baca & tambah | riwayat Tanya AI, catatan bacaan |
| `chat_req/{uid}/{id}` | tulis baru | pertanyaan Tanya AI `{question, ts, device_code?}`, dijawab jembatan |
| `chat_res/{uid}/{id}` | dengarkan | `{ok, reply, provider, done_ms}` |
| `push_tokens/{uid}/{token}` | tulis saat login, hapus saat keluar | `{platform: "android", updated_at}`. Dipakai dashboard untuk mengirim push **Focus Shield** (Jangan Ganggu otomatis walau aplikasi ditutup) |
| `claim_req/{uid}/{id}` | tulis baru | hasil scan QR lampu `{device_code, secret, ts}` |
| `claim_res/{uid}/{id}` | dengarkan | `{status: waiting_dock / done / error, message, expires_ms, device_code}`. Setelah scan, HP harus ditaruh di dock dalam 2 menit |
| `notices/{uid}` | dengarkan | pemberitahuan, mis. "Lampu sekarang dipakai Budi" saat lampu dipindah lewat QR |

**Focus Shield lewat push (gratis di paket Spark):** saat sesi di lampu mulai atau selesai, jembatan (dashboard) mengirim pesan data Firebase Cloud Messaging ke HP pemilik lampu. Tidak perlu pengaturan tambahan selain memakai `database.rules.json` terbaru (ada bagian `push_tokens`). Bila ingin mematikan push, isi `PUSH_ENABLED=false` di `.env`.

Lampu ditautkan dari Android dengan **scan QR** di bawah lampu. Kode pairing di dalam QR diperiksa server (jembatan), lalu pengguna menaruh HP di dock dalam 2 menit sebagai bukti ada di dekat lampu. Lampu otomatis pindah dari akun lama. Admin mencetak QR dari Panel Admin → Perangkat.

## Langkah 11 — Daftarkan aplikasi Android (Tahap E)

Ikuti `android-app/README.md` bagian 1. Package name: **`id.thematrix.focuslamp`**. File `google-services.json` disimpan di `android-app/app/` dan tidak di-commit.

## Batas paket gratis & cara FocusLamp menghematnya

| Batas Spark (Realtime Database) | Cara FocusLamp tetap aman |
|---|---|
| Penyimpanan 1 GB | Prediksi ML dibatasi ±3.000 data terbaru per lampu, sisanya dihapus otomatis |
| Unduhan 10 GB/bulan | Dashboard membaca dari salinan lokal; database penuh hanya diunduh sekali saat dashboard menyala |
| 100 koneksi bersamaan | Cukup untuk tim + juri (1 koneksi per dashboard / HP) |
| Tulisan | Detak "lampu masih hidup" ditulis paling sering tiap 15 detik, bukan tiap 2 detik |

## Kalau ada masalah

| Gejala | Solusi |
|---|---|
| Sidebar: *Database: SQLite lokal* padahal `.env` sudah `firebase` | Jalankan `python backend-fastapi\cek_firebase.py` dan baca baris GAGAL-nya. Lihat juga tulisan *Firebase gagal: …* di halaman `/health` |
| `Permission denied` saat cek koneksi | File kunci berasal dari project lain. Unduh ulang dari project yang benar |
| Login selalu "password salah" padahal benar | Pastikan Langkah 2 (Email/Password) aktif dan Web API Key berasal dari project yang sama |
| Lupa password admin | Firebase Console → Authentication → pilih akun admin → menu ⋮ → **Reset password**, atau ubah `ADMIN_INITIAL_PASSWORD` lalu hapus data `users/<uid admin>` dan nyalakan ulang dashboard |
| Kunci terlanjur ter-upload ke GitHub | Segera: Project settings → Service accounts → **Manage service account permissions** → hapus kunci lama, buat kunci baru, lalu hapus file dari riwayat repo |

## Untuk pengembang: uji aturan keamanan tanpa internet

```bat
cd firebase
npm install
npm test
```
