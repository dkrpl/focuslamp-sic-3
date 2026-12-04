package id.thematrix.focuslamp.core

import java.net.URLDecoder

/*
 * Logika alur sesi fokus, kunci layar, dan tautan lampu lewat QR.
 * Tanpa library Android, jadi diuji di komputer biasa (CoreSelfTest.kt).
 */

/** Pilihan timer: tombol cepat + isian bebas. Batas sama dengan firmware lampu (1–180 menit). */
object TimerChoice {
    val PRESETS = listOf(15, 25, 45, 60)
    const val MIN = 1
    const val MAX = 180

    /** Isian bebas pengguna: null bila kosong/tidak valid. */
    fun parse(text: String): Int? = text.trim().toIntOrNull()?.takeIf { it in MIN..MAX }

    fun error(text: String): String? = when {
        text.isBlank() -> "Isi jumlah menit dulu."
        text.trim().toIntOrNull() == null -> "Isi dengan angka, misalnya 7."
        parse(text) == null -> "Durasi $MIN–$MAX menit."
        else -> null
    }
}

/**
 * Kunci layar (Sematkan aplikasi) selama sesi fokus berjalan.
 *
 * - Terkunci saat lampu melaporkan sesi berjalan.
 * - PENGAMAN: lepas otomatis bila waktu sesi seharusnya sudah habis, walau kabar "selesai" tidak pernah datang
 *   (misalnya dashboard/internet mati). Waktu dihitung dari sisa timer terakhir yang diketahui + jeda 1 menit.
 * - Tombol Darurat (tahan 3 detik) melepas kunci sampai sesi itu berakhir.
 */
object FocusLock {
    const val GRACE_MS = 60_000L
    const val MAX_UNKNOWN_MS = 3 * 60 * 60_000L   // sisa timer tidak diketahui: paling lama 3 jam
    const val EMERGENCY_HOLD_MS = 3_000L

    /** Kapan kunci paling lambat dilepas (ms). */
    fun deadlineMs(live: LiveState): Long {
        val base = if (live.updatedAtMs > 0) live.updatedAtMs else 0L
        val remain = live.remainingS ?: live.targetS
        return if (remain == null) base + MAX_UNKNOWN_MS else base + remain * 1000L + GRACE_MS
    }

    fun shouldLock(live: LiveState?, nowMs: Long, suppressed: Boolean): Boolean {
        if (live == null || !live.inSession || suppressed) return false
        return nowMs <= deadlineMs(live)
    }

    /** true bila kunci lepas karena waktu habis (bukan karena kabar sesi selesai). */
    fun expired(live: LiveState?, nowMs: Long): Boolean = live != null && live.inSession && nowMs > deadlineMs(live)
}

/** Isi QR di bawah lampu: focuslamp://pair?d=<kode lampu>&k=<kode pairing>. */
data class PairCode(val deviceCode: String, val secret: String)

object Pairing {
    const val WAIT_SEC = 120
    private val CODE = Regex("^[A-Za-z0-9_-]{2,40}$")
    private val SECRET = Regex("^[A-Za-z0-9_-]{6,80}$")

    fun parse(raw: String?): PairCode? {
        val text = raw?.trim() ?: return null
        if (!text.startsWith("focuslamp://pair?", ignoreCase = true)) return null
        val params = text.substringAfter('?').split('&').mapNotNull { part ->
            val i = part.indexOf('=')
            if (i <= 0) null else part.substring(0, i) to runCatching { URLDecoder.decode(part.substring(i + 1), "UTF-8") }.getOrNull()
        }.toMap()
        val code = params["d"]?.trim() ?: return null
        val secret = params["k"]?.trim() ?: return null
        if (!CODE.matches(code) || !SECRET.matches(secret)) return null
        return PairCode(code, secret)
    }

    fun request(p: PairCode, nowMs: Long): Map<String, Any> = mapOf("device_code" to p.deviceCode, "secret" to p.secret, "ts" to nowMs)
}

/** Status scan QR dari jembatan (claim_res/{uid}/{id}). */
data class ClaimStatus(val status: String, val message: String, val expiresMs: Long, val deviceCode: String) {
    val waiting: Boolean get() = status == "waiting_dock"
    val done: Boolean get() = status == "done"
    val failed: Boolean get() = status == "error"

    fun secondsLeft(nowMs: Long): Int = if (expiresMs <= 0) 0 else ((expiresMs - nowMs) / 1000L).toInt().coerceAtLeast(0)

    companion object {
        fun from(raw: Any?): ClaimStatus? {
            val m = raw.asMap()
            if (m.isEmpty()) return null
            return ClaimStatus(m.str("status"), m.str("message"), m.long("expires_ms"), m.str("device_code"))
        }
    }
}

/** Pemberitahuan untuk pemilik lama saat lampunya dipakai orang lain (notices/{uid}). */
data class Notice(val id: String, val message: String, val ts: Long) {
    companion object {
        fun latest(raw: Any?): Notice? = raw.asMap().entries.maxByOrNull { it.value.asMap().long("ts") }?.let { (k, v) ->
            val m = v.asMap()
            Notice(k, m.str("message"), m.long("ts"))
        }
    }
}
