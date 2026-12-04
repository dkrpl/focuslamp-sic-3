# FocusLamp Android (Kotlin + Jetpack Compose + Firebase)

Aplikasi untuk **pengguna** FocusLamp. Pengguna cukup memakai aplikasi ini; dashboard web khusus admin/tim.

| Layar | Isi |
|---|---|
| **Masuk / Daftar** | Email + password (Firebase Authentication), lupa password lewat email |
| **Beranda** | Progres hari ini, tombol **Mulai Sesi Fokus**, **Saran untukmu** (hari apa, berapa menit, jam berapa), status lampu, streak, Focus Score |
| **Live** | Atur timer → taruh HP di dock → tekan START di lampu; timer, kondisi belajar, sensor, kejadian terbaru |
| **Riwayat** | Grafik 7 hari + garis target, pencapaian, semua sesi (catat alasan sesi yang tidak tuntas) |
| **Tanya AI** | Bahasa sehari-hari (tanpa istilah sensor/ML), tetap berdasarkan data lampu & riwayatmu (Gemini / Ollama) |
| **Profil** | Ubah nama & target harian, **scan QR lampu**, izin Jangan Ganggu, status server, keluar |

### Alur sesi fokus

1. **Mulai Sesi Fokus** → pilih timer (15/25/45/60 atau **isi bebas** 1–180 menit) → **Siap**. Durasi dikirim ke lampu.
2. Bila izin *Jangan Ganggu* belum ada, aplikasi meminta izin **sekali** di langkah ini.
3. Layar "Tinggal 2 langkah": **taruh HP di dock**, lalu **tekan tombol START di lampu**.
4. Sesi berjalan: HP **terkunci di aplikasi** (fitur Android *Sematkan aplikasi*, mirip Akses Terpandu di iPhone), notifikasi disenyapkan, layar tetap menyala.
5. **Tombol END di lampu** atau timer habis → kunci lepas, Jangan Ganggu mati, notifikasi masuk lagi.

Pengaman:
- Kunci **lepas otomatis** saat waktu sesi seharusnya habis (+1 menit), walau kabar "selesai" tidak sampai (mis. server/internet mati).
- Tombol **Darurat** di layar terkunci harus **ditahan 3 detik**: kunci dibuka dan sesi dihentikan.
- Android selalu punya jalan keluar darurat sendiri (tahan Kembali + Ringkasan). Supaya lebih ketat, nyalakan *"Minta PIN sebelum melepas sematan"* di Pengaturan HP.
- Kunci hanya bisa dipasang bila aplikasi **terbuka** saat sesi mulai (aturan Android). Bila aplikasi ditutup, Jangan Ganggu tetap menyala lewat push dari server.

### Menautkan lampu dengan QR

Admin mencetak stiker QR dari dashboard (Panel Admin → Perangkat) dan menempelnya di bawah lampu. Pengguna:
1. **Scan QR lampu** (Beranda / Live / Profil). Pemindai bawaan Google Play Services, tanpa izin kamera.
2. Taruh HP di dock **dalam 2 menit** (bukti benar-benar ada di dekat lampu).
3. Lampu pindah ke akun ini. Pemilik lama otomatis terlepas dan mendapat pemberitahuan. Riwayat tiap akun tidak tercampur.

Lampu tidak bisa dipindah saat sesi sedang berjalan.

### Cara aplikasi terhubung

```
Android ──(Firebase: baca live, kirim perintah & pertanyaan)──► Firebase ◄── Jembatan (dashboard web) ──MQTT──► Lampu ESP32
```

- Aplikasi **tidak** menyimpan kunci MQTT, kunci AI, atau password apa pun.
- Timer, scan QR, dan Tanya AI diteruskan oleh **server FocusLamp** (dashboard Streamlit yang dijalankan tim di laptop atau Streamlit Cloud). Saat server mati, aplikasi menampilkan peringatan kuning.
- Kode pairing di QR diperiksa server, bukan di HP.

---

## Menjalankan di Android Studio

### 1. Siapkan Firebase (sekali)

Firebase project harus sudah dibuat sesuai `firebase/PANDUAN_FIREBASE.md` (Langkah 1–4: project, Email/Password, Realtime Database, aturan keamanan).

1. Firebase Console → ikon ⚙️ → **Project settings** → tab **General** → bagian *Your apps* → klik ikon **Android**.
2. *Android package name*: **`id.thematrix.focuslamp`** (harus persis). Nickname: `FocusLamp Android`. SHA-1 boleh dikosongkan.
3. **Register app** → **Download google-services.json**.
4. Simpan file itu di **`android-app/app/google-services.json`**. File ini sudah di-`.gitignore`, jadi tiap anggota tim mengunduhnya sendiri.
5. Lewati langkah "Add Firebase SDK", karena sudah ada di kode.

> Unduh `google-services.json` **setelah** Realtime Database dibuat. Kalau terlanjur mengunduh sebelumnya, unduh ulang supaya alamat database ikut tercantum.

### 2. Buka proyek

1. Android Studio → **File → Open** → pilih folder **`android-app`** (bukan folder `SIC-8.3`).
2. Tunggu **Gradle Sync** selesai. Pertama kali bisa 5–15 menit karena mengunduh library.
3. Kalau muncul tawaran **AGP Upgrade Assistant**, pilih **Don't remind me again for this project**. Versi sengaja dikunci supaya stabil sampai demo.
4. Kalau diminta memasang **Android SDK Platform 35**, klik **Install**.

### 3. Jalankan

- **HP sungguhan (disarankan):** aktifkan *Opsi pengembang → USB debugging*, colok ke laptop, pilih HP di daftar perangkat, lalu klik ▶ **Run**.
- **Emulator:** Device Manager → buat perangkat (Pixel, Android 14/15) → ▶ **Run**.

### 4. Buat file APK (untuk dibagikan ke juri / anggota tim)

**Build → Build App Bundle(s) / APK(s) → Build APK(s)** → klik *locate*. File ada di `android-app/app/build/outputs/apk/debug/app-debug.apk`.

---

## Checklist uji (lakukan berurutan)

1. Nyalakan dashboard web dalam **mode Firebase**. Sidebar harus menunjukkan *Database: Firebase* dan *Jembatan Android aktif*.
2. Di Android: **Masuk** dengan akun yang sama dengan web. Atau **Daftar**, lalu akun itu harus bisa login di web juga.
3. Beranda menampilkan nama, progres, dan status lampu.
4. **Scan QR lampu** → taruh HP di dock dalam 2 menit → lampu muncul. Tab **Live**: chip *Online*, timer, kondisi, dan sensor bergerak.
5. **Mulai Sesi Fokus** → isi **7** menit → **Siap** → beri izin Jangan Ganggu → taruh HP di dock → tekan **START** di lampu → HP terkunci, ikon Jangan Ganggu muncul.
6. Tekan **END** di lampu → kunci lepas, notifikasi normal → tab **Riwayat** bertambah satu sesi. Ketuk sesi itu → pilih alasan → tersimpan.
7. **Tanya AI** → ketuk salah satu pertanyaan cepat → jawaban muncul dengan *Sumber: Gemini* (atau Ollama di laptop).
8. **Profil** → ubah target harian menjadi 90 → angka target di Beranda (Android dan web) ikut berubah.
9. Saat terkunci, **tahan tombol Darurat 3 detik** → kunci terbuka dan sesi berhenti.
10. Tutup aplikasi (geser dari daftar aplikasi) → tekan START di lampu → Jangan Ganggu tetap menyala (lewat push), tanpa kunci layar.
11. Scan QR yang sama dari HP/akun lain → taruh HP itu di dock → lampu pindah; HP lama mendapat pemberitahuan.
12. Matikan dashboard → dalam ±45 detik muncul peringatan "Server FocusLamp sedang tidak aktif".

---

## Uji logika (tanpa HP)

Logika inti di `core/` (membaca data Firebase, statistik, timer, perintah) diuji dengan 650 cek (termasuk kunci layar, QR, saran per hari, dan masuk pakai username), termasuk 300 kasus yang angkanya dihitung oleh **server Python asli**. Hasil statistik di HP dan di web harus sama persis.

- Android Studio: klik kanan folder `app/src/test` → **Run 'Tests in…'**
- Terminal: `gradlew test` (Windows: `gradlew.bat test`)

---

## Kalau ada masalah

| Gejala | Solusi |
|---|---|
| `File google-services.json is missing` | Lakukan bagian 1, lalu letakkan file di `android-app/app/` |
| Sync gagal mengunduh library | Cek internet / matikan VPN, lalu **File → Sync Project with Gradle Files** |
| Crash saat buka: *Failed to get FirebaseDatabase instance* | `google-services.json` diunduh sebelum Realtime Database dibuat. Unduh ulang |
| "Akses ditolak oleh aturan keamanan" | Aturan di `firebase/database.rules.json` belum di-Publish ke Firebase Console |
| Lampu tidak muncul | Tautkan lampu lewat dashboard web dengan akun yang **sama** |
| Tombol Mulai abu-abu | Baca keterangan di bawah tombol. Biasanya jembatan mati atau MQTT belum tersambung |
| Tanya AI: "Jembatan sedang mati" | Buka dashboard web (laptop / Streamlit Cloud) |
| Error saat build | Cek **pesan error pertama** di tab *Build*, pastikan JDK 17 dan `google-services.json` sudah terpasang, lalu **Build → Clean Project** |

## Struktur kode

```
app/src/main/java/id/thematrix/focuslamp/
├── core/            # logika murni (tanpa Android) — diuji CoreLogicTest
│   ├── Models.kt    # bentuk data Firebase (profil, lampu, live, sesi, chat)
│   ├── Logic.kt     # statistik (= rumus web), format teks, perintah, validasi
│   ├── Focus.kt     # timer bebas, kunci layar + pengaman, isi QR lampu
│   └── Advice.kt    # saran per hari (rumus kembar dengan server)
├── data/Repo.kt     # semua akses Firebase (Auth + Realtime Database)
├── data/PushTokens.kt  # token push HP untuk Focus Shield
├── FocusLampMessagingService.kt  # menerima push sesi mulai/selesai (walau aplikasi ditutup)
├── MainViewModel.kt # data untuk layar (realtime), perintah lampu, Tanya AI
├── FocusShield.kt   # mode Jangan Ganggu otomatis
├── MainActivity.kt
└── ui/              # layar Jetpack Compose (Beranda, Live, Riwayat, Tanya AI, Profil, Masuk)
    └── FocusFlow.kt # atur timer, menunggu dock, layar terkunci + Darurat, dialog scan QR
```
