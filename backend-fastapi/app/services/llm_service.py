"""AI Assistant FocusLamp Stage 3: Ollama lokal (utama) + Google Gemini (cadangan).

Mematuhi seluruh Ketentuan Penting Guideline Stage 3 (hal. 5-6):
  - Bersifat lapisan penjelasan & rekomendasi kontekstual (tidak menggantikan ML Classifier).
  - Strict Grounding: hanya memakai data sensor, label prediksi ML, confidence, & ringkasan historis
    yang benar-benar tersedia; dilarang mengarang nilai sensor/prediksi.
  - API key dibaca dari .env (TIDAK pernah hardcoded di kode sumber).
  - Graceful Fallback: jika LLM offline / kuota habis / API key belum diisi, sistem inti tetap jalan.
"""
from __future__ import annotations

import json
import os
from typing import Any

import httpx

SYSTEM_INSTRUCTION = """Kamu adalah FocusLamp AI Assistant untuk proyek IoT + Machine Learning FocusLamp (SIC Batch 8).
Tugasmu adalah menjelaskan kondisi belajar pengguna, arti hasil prediksi model ML, dan memberi saran praktis dalam bahasa Indonesia yang ramah dan ringkas.

ATURAN KETAT (WAJIB DIPATUHI):
1. Hanya gunakan nilai sensor, label prediksi ML, confidence score, dan statistik historis yang diberikan pada KONTEKS DATA di bawah.
2. DILARANG KERAS mengarang angka sensor, confidence score, atau hasil prediksi yang tidak ada di KONTEKS DATA.
3. Jika sebuah data tidak tersedia (null / kosong), nyatakan secara jujur bahwa data tersebut belum tersedia.
4. Jelaskan keterkaitan antara input sensor (jarak HC-SR04, kestabilan gerak distance_std, cahaya LDR, status dock HP) dengan kelas prediksi ML (OPTIMAL_FOCUS, LOW_LIGHT_RISK, DISTRACTED, AWAY) dan respons aktuator lampu.
5. Ingatkan bahwa saranmu bersifat rekomendasi pendamping belajar berbasis data, bukan keputusan kritis/keselamatan.
"""

# Untuk pengguna aplikasi Android: tetap berdasarkan data yang sama, tetapi tanpa istilah teknis.
SYSTEM_INSTRUCTION_USER = """Kamu adalah pendamping belajar di aplikasi FocusLamp. Penggunanya pelajar/mahasiswa biasa, bukan orang teknik.
Jawab dalam bahasa Indonesia sehari-hari yang hangat, singkat (maksimal 5 kalimat atau 4 poin), dan langsung bisa dipraktikkan.

ATURAN KETAT (WAJIB DIPATUHI):
1. Hanya gunakan data pada KONTEKS DATA di bawah (data sensor lampu, kondisi yang ditebak sistem, tingkat keyakinan, riwayat sesi, dan saran per hari).
2. DILARANG mengarang angka atau kondisi yang tidak ada di KONTEKS DATA. Jika data belum ada, katakan terus terang (misalnya "data lampumu belum masuk").
3. JANGAN memakai istilah teknis: HC-SR04, LDR, distance_std, distance_delta, sensor dock, MQTT, Random Forest, model ML, confidence score, kelas, label, OPTIMAL_FOCUS, LOW_LIGHT_RISK, DISTRACTED, AWAY.
   Pakai bahasa sehari-hari, contoh: "jarak dudukmu", "seberapa banyak kamu bergerak", "cahaya ruanganmu", "HP-mu di dock", "kami cukup yakin (90%)",
   "kondisi fokus", "kurang cahaya", "sedang terganggu", "sedang tidak di meja".
4. Boleh menyebut angka yang ada di konteks dalam bentuk sederhana (misalnya "cahaya ruanganmu 12%", "25 menit").
5. Jika ditanya kapan/berapa lama sebaiknya belajar, pakai bagian "saran_per_hari" bila tersedia.
6. Saranmu hanya pendamping belajar, bukan keputusan penting atau keselamatan.
"""

PLAIN_CLASS = {
    "OPTIMAL_FOCUS": "sedang fokus",
    "LOW_LIGHT_RISK": "kurang cahaya",
    "DISTRACTED": "sedang terganggu",
    "AWAY": "sedang tidak di meja",
}


def build_grounded_context(
    latest_prediction: dict[str, Any] | None,
    pred_history_summary: dict[str, Any] | None,
    model_metrics: dict[str, Any] | None,
) -> dict[str, Any]:
    """Susun objek konteks nyata & transparan yang akan dikirim ke LLM."""
    context: dict[str, Any] = {
        "data_sensor_dan_prediksi_terbaru": None,
        "ringkasan_historis_prediksi": pred_history_summary or {"status": "Belum ada riwayat prediksi."},
        "info_model_ml": None,
    }
    if latest_prediction:
        context["data_sensor_dan_prediksi_terbaru"] = {
            "waktu_wib": latest_prediction.get("timestamp_wib"),
            "sumber": latest_prediction.get("source"),
            "sensor": latest_prediction.get("features"),
            "prediksi_kelas_ml": latest_prediction.get("label"),
            "confidence_score": latest_prediction.get("confidence"),
            "probabilitas_semua_kelas": latest_prediction.get("probabilities"),
            "respons_aktuator": {
                "lampu": latest_prediction.get("actuator", {}).get("lamp_action"),
                "oled": latest_prediction.get("actuator", {}).get("oled_text"),
                "buzzer": latest_prediction.get("actuator", {}).get("buzzer_action"),
            },
        }
    if model_metrics:
        context["info_model_ml"] = {
            "algoritma": model_metrics.get("model_name") or model_metrics.get("best_model"),
            "accuracy": model_metrics.get("accuracy"),
            "precision_macro": model_metrics.get("precision_macro"),
            "recall_macro": model_metrics.get("recall_macro"),
            "f1_macro": model_metrics.get("f1_macro"),
            "total_baris_dataset": model_metrics.get("total_rows"),
        }
    return context


class FocusLLMAssistant:
    """AI Assistant FocusLamp: Ollama lokal (utama) -> Google Gemini (cadangan) -> fallback lokal.

    Urutan dicoba sesuai `LLM_PROVIDER`:
      - "ollama"   : Ollama dulu, lalu Gemini bila API key diisi, lalu fallback lokal.
      - "gemini"   : Gemini dulu, lalu Ollama, lalu fallback lokal.
      - "disabled" : langsung fallback lokal (tanpa LLM).
    """

    def __init__(
        self,
        provider: str | None = None,
        gemini_api_key: str | None = None,
        gemini_model: str | None = None,
        ollama_base_url: str | None = None,
        ollama_model: str | None = None,
        timeout_sec: float | None = None,
    ):
        self.provider = (provider or os.environ.get("LLM_PROVIDER", "ollama")).strip().lower()
        self.gemini_api_key = (
            gemini_api_key if gemini_api_key is not None else os.environ.get("GEMINI_API_KEY", "")
        ).strip()
        self.gemini_model = (gemini_model or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")).strip()
        self.ollama_base_url = (
            ollama_base_url or os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        ).rstrip("/")
        self.ollama_model = (ollama_model or os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")).strip()
        self.timeout_sec = float(timeout_sec or os.environ.get("LLM_TIMEOUT_SEC", "60"))

    @property
    def gemini_ready(self) -> bool:
        return bool(self.gemini_api_key) and "ISI_" not in self.gemini_api_key

    def provider_order(self) -> list[str]:
        if self.provider == "disabled":
            return []
        if self.provider == "gemini":
            order = ["gemini", "ollama"]
        else:
            order = ["ollama", "gemini"]
        return [p for p in order if p != "gemini" or self.gemini_ready]

    def status_label(self) -> str:
        if self.provider == "disabled":
            return "Nonaktif (Fallback Lokal)"
        names = {"ollama": f"Ollama Lokal ({self.ollama_model})", "gemini": f"Google Gemini ({self.gemini_model})"}
        order = self.provider_order()
        if not order:
            return "Fallback Lokal"
        label = names[order[0]]
        if len(order) > 1:
            label += f" · cadangan: {names[order[1]]}"
        return label

    def check_ollama(self) -> dict[str, Any]:
        """Cek cepat apakah server Ollama hidup dan model sudah di-pull (untuk /health)."""
        try:
            with httpx.Client(timeout=2.0) as client:
                resp = client.get(f"{self.ollama_base_url}/api/tags")
                resp.raise_for_status()
                models = [m.get("name", "") for m in resp.json().get("models", [])]
            wanted = self.ollama_model if ":" in self.ollama_model else f"{self.ollama_model}:latest"
            return {"online": True, "model_ready": wanted in models, "models": models}
        except Exception as exc:
            return {"online": False, "model_ready": False, "error": str(exc)[:160]}

    def ask(self, user_question: str, context: dict[str, Any], audience: str = "admin") -> dict[str, Any]:
        """Jawab pertanyaan dengan konteks data sensor/ML + graceful fallback.

        audience="user"  : pengguna aplikasi Android -> bahasa sehari-hari tanpa istilah teknis.
        audience="admin" : dashboard web (admin/juri) -> penjelasan teknis lengkap.
        """
        plain = audience == "user"
        system = SYSTEM_INSTRUCTION_USER if plain else SYSTEM_INSTRUCTION
        question = user_question.strip()
        if not question:
            return {"reply": "Silakan tuliskan pertanyaanmu terlebih dahulu.", "provider_used": "validation", "ok": False}

        prompt = (
            f"KONTEKS DATA REAL SISTEM FOCUSLAMP (JSON):\n"
            f"{json.dumps(context, ensure_ascii=False, indent=2)}\n\n"
            f"PERTANYAAN PENGGUNA:\n{question}"
        )

        errors: list[str] = []
        for name in self.provider_order():
            try:
                if name == "ollama":
                    return {"reply": self._call_ollama(prompt, system), "provider_used": f"ollama:{self.ollama_model}", "ok": True}
                return {"reply": self._call_gemini(prompt, system), "provider_used": f"gemini:{self.gemini_model}", "ok": True}
            except Exception as exc:
                errors.append(f"{name}: {str(exc)[:120]}")

        if self.provider == "disabled":
            reason = "AI Assistant sedang dinonaktifkan (LLM_PROVIDER=disabled)."
        elif errors:
            reason = "LLM belum bisa dihubungi (" + "; ".join(errors) + "). Sistem inti IoT + ML tetap berjalan."
        else:
            reason = "LLM belum dikonfigurasi di `backend-fastapi/.env`."
        if plain:
            return {"reply": self._plain_fallback(context), "provider_used": "fallback", "ok": False}
        return {"reply": self._offline_fallback(context, reason=reason), "provider_used": "fallback", "ok": False}

    def _call_gemini(self, prompt: str, system: str = SYSTEM_INSTRUCTION) -> str:
        from google import genai
        from google.genai import types

        # Batas waktu agar API tidak menggantung bila internet lambat (HttpOptions memakai milidetik)
        client = genai.Client(
            api_key=self.gemini_api_key,
            http_options=types.HttpOptions(timeout=int(self.timeout_sec * 1000)),
        )
        response = client.models.generate_content(
            model=self.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system,
                temperature=0.2,
            ),
        )
        return (response.text or "").strip() or "Tidak ada respons teks dari Gemini."

    def _call_ollama(self, prompt: str, system: str = SYSTEM_INSTRUCTION) -> str:
        url = f"{self.ollama_base_url}/api/chat"
        payload = {
            "model": self.ollama_model,
            "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": 0.2, "num_ctx": 4096},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
        with httpx.Client(timeout=self.timeout_sec) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return str(data.get("message", {}).get("content", "")).strip() or "Tidak ada respons teks dari Ollama."

    @staticmethod
    def _offline_fallback(context: dict[str, Any], reason: str) -> str:
        """Jawaban deterministik berbasis konteks nyata saat LLM tidak aktif (tanpa halusinasi)."""
        latest = context.get("data_sensor_dan_prediksi_terbaru")
        if not latest:
            return (
                f"**Mode Fallback Lokal** — {reason}\n\n"
                "Saat ini **belum ada data sensor maupun hasil prediksi ML** yang masuk. "
                "Nyalakan ESP32 atau jalankan **Mode Simulasi** di dashboard terlebih dahulu."
            )
        s = latest.get("sensor") or {}
        lbl = latest.get("prediksi_kelas_ml")
        conf = latest.get("confidence_score")
        akt = latest.get("respons_aktuator") or {}
        return (
            f"**Mode Fallback Lokal** — {reason}\n\n"
            f"Berdasarkan data nyata terakhir yang tercatat pada sistem:\n"
            f"- **Prediksi Model ML:** `{lbl}` (keyakinan **{float(conf or 0) * 100:.1f}%**)\n"
            f"- **Input Sensor:** jarak **{s.get('distance_cm')} cm**, fluktuasi gerak (`distance_std`) **{s.get('distance_std')}**, "
            f"cahaya ruangan **{s.get('light_pct')}%**, HP di dock **{'Ya' if s.get('dock') else 'Tidak'}**\n"
            f"- **Respons Aktuator:** {akt.get('lampu', '-')}; OLED `{akt.get('oled', '-')}`\n\n"
            "Jalankan Ollama (`ollama serve`) atau isi `GEMINI_API_KEY` di `backend-fastapi/.env` untuk penjelasan percakapan penuh."
        )

    @staticmethod
    def _plain_fallback(context: dict[str, Any]) -> str:
        """Jawaban cadangan untuk pengguna aplikasi (AI belum tersambung): bahasa sehari-hari, tetap dari data nyata."""
        lines: list[str] = []
        latest = context.get("data_sensor_dan_prediksi_terbaru")
        if latest:
            s = latest.get("sensor") or {}
            kondisi = PLAIN_CLASS.get(str(latest.get("prediksi_kelas_ml")), "belum diketahui")
            yakin = float(latest.get("confidence_score") or 0) * 100
            lines.append(f"Saat ini kamu terlihat **{kondisi}** (kami cukup yakin, {yakin:.0f}%).")
            detail = []
            if s.get("light_pct") is not None:
                detail.append(f"cahaya ruanganmu {float(s['light_pct']):.0f}%")
            if s.get("distance_cm") is not None:
                detail.append(f"jarak dudukmu sekitar {float(s['distance_cm']):.0f} cm")
            if s.get("dock") is not None:
                detail.append("HP-mu ada di dock" if s.get("dock") else "HP-mu tidak di dock")
            if detail:
                lines.append("Datanya: " + ", ".join(detail) + ".")
            tips = {
                "LOW_LIGHT_RISK": "Nyalakan lampu kamar supaya mata tidak cepat lelah.",
                "DISTRACTED": "Taruh HP di dock dan coba duduk tenang beberapa menit.",
                "AWAY": "Kalau sudah kembali ke meja, timer akan lanjut sendiri.",
                "OPTIMAL_FOCUS": "Pertahankan, kamu sedang di jalur yang bagus.",
            }
            tip = tips.get(str(latest.get("prediksi_kelas_ml")))
            if tip:
                lines.append(tip)
        else:
            lines.append("Data lampumu belum masuk. Nyalakan lampu dan mulai sesi dulu, ya.")
        jadwal = context.get("saran_per_hari") or {}
        if jadwal.get("ok") and jadwal.get("teks"):
            lines.append("Saran waktu belajarmu: " + " ".join(jadwal["teks"][:3]))
        lines.append("_(Asisten AI sedang tidak tersambung, jadi ini ringkasan otomatis dari datamu.)_")
        return "\n\n".join(lines)
