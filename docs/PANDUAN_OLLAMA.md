# Panduan Ollama — AI Lokal di Laptop (Tanya AI)

Tanya AI di FocusLamp memakai AI **berlapis**, supaya selalu ada jawaban:

| Urutan | Di laptop (`LLM_PROVIDER=ollama`) | Di Streamlit Cloud (`LLM_PROVIDER=gemini`) |
|---|---|---|
| 1 | **Ollama** (AI lokal, gratis, data tidak keluar laptop) | **Gemini** (online) |
| 2 | Gemini (bila Ollama mati / lambat) | — (Ollama tidak ada di Cloud) |
| 3 | Ringkasan otomatis dari data (tanpa AI) | Ringkasan otomatis dari data |

Semua lapisan memakai **data nyata** milik pengguna: prediksi sensor terbaru, riwayat sesi, target harian, dan hasil evaluasi model. Data yang dikirim ke AI bisa dilihat di dashboard lewat sakelar *konteks* di Tanya AI.

Waktu: ±15 menit (sebagian besar menunggu unduhan ±2 GB).

---

## Langkah 1 — Pasang Ollama

1. Buka [ollama.com/download](https://ollama.com/download) → **Windows** → jalankan installernya.
2. Setelah terpasang, Ollama berjalan di latar belakang (ikon llama di pojok kanan bawah taskbar).
3. Cek di Command Prompt:
   ```bat
   ollama --version
   ```

## Langkah 2 — Unduh model

```bat
ollama pull qwen2.5:3b
```

Ukurannya ±1,9 GB. Model ini cukup paham bahasa Indonesia dan muat di GPU RTX 3050.

Coba langsung:

```bat
ollama run qwen2.5:3b "Jelaskan dalam 2 kalimat kenapa cahaya ruangan penting saat belajar."
```

Lalu cek apakah model memakai GPU:

```bat
ollama ps
```

Kolom **PROCESSOR** idealnya `100% GPU`. Kalau tertulis CPU, jawaban tetap keluar, hanya lebih lambat.

| Pilihan model | Ukuran | Kapan dipakai |
|---|---|---|
| `qwen2.5:3b` (bawaan) | ±1,9 GB | Seimbang antara cepat & pintar |
| `qwen2.5:1.5b` | ±1 GB | Laptop terasa berat / jawaban terlalu lama |

Untuk mengganti model: `ollama pull <nama>`, lalu ubah `OLLAMA_MODEL` di `.env`.

## Langkah 3 — Atur `backend-fastapi\.env`

```ini
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:3b
LLM_TIMEOUT_SEC=60
# Cadangan online (opsional tapi disarankan): https://aistudio.google.com/apikey
GEMINI_API_KEY=(kunci Gemini)
GEMINI_MODEL=gemini-3.5-flash-lite
```

## Langkah 4 — Cek di dashboard

1. Jalankan `web-streamlit\run_dashboard.bat`.
2. Sidebar **Status Sistem** menunjukkan **AI: Ollama Lokal (qwen2.5:3b)**.
3. Buka **Tanya AI** → ketuk salah satu pertanyaan cepat. Di bawah jawaban tertulis sumbernya, misalnya **Ollama · qwen2.5:3b**.
4. Uji cadangan: tutup Ollama (klik kanan ikon → *Quit*), lalu bertanya lagi. Jawaban sekarang datang dari Gemini, atau dari ringkasan otomatis bila Gemini tidak diisi.

## Hubungannya dengan aplikasi Android

Pertanyaan dari Android dijawab oleh **jembatan yang sedang aktif**:
- Jembatan = **laptop** → dijawab **Ollama** (cadangan Gemini).
- Jembatan = **Streamlit Cloud** → dijawab **Gemini**.

Dua-duanya memakai data yang sama, jadi isi jawabannya setara. Hanya gaya bahasanya yang sedikit berbeda.

---

## Tips hari demo

- **Panaskan model 5 menit sebelum demo**: ajukan satu pertanyaan apa saja. Pertanyaan pertama lebih lambat (10–20 detik) karena model baru dimuat ke GPU; berikutnya jauh lebih cepat.
- Tutup tab Chrome dan aplikasi berat lain, karena RAM laptop 12 GB dipakai bersama dashboard dan model.
- Kalau internet venue buruk, Ollama tetap jalan tanpa internet. Hanya data lampu (MQTT) yang butuh internet atau hotspot.

## Kalau ada masalah

| Gejala | Solusi |
|---|---|
| Sidebar: AI bukan Ollama | Pastikan `LLM_PROVIDER=ollama` di `.env`, lalu jalankan ulang dashboard |
| Jawaban selalu dari Gemini / ringkasan | Ollama belum jalan. Buka aplikasi Ollama, lalu cek dengan `ollama list` |
| `model "qwen2.5:3b" not found` | Jalankan `ollama pull qwen2.5:3b` |
| Jawaban terlalu lama / habis waktu | Pakai `qwen2.5:1.5b`, atau naikkan `LLM_TIMEOUT_SEC=90` |
| `ollama ps` menunjukkan CPU | Perbarui driver NVIDIA, lalu restart Ollama |

## Sumber

- [Ollama — qwen2.5:3b](https://registry.ollama.ai/library/qwen2.5:3b)
- [Qwen — menjalankan dengan Ollama](https://qwen.readthedocs.io/en/stable/run_locally/ollama.html)
