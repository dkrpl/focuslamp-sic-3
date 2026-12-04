package id.thematrix.focuslamp.core

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.ZonedDateTime
import kotlin.math.max
import kotlin.math.min
import kotlin.math.round

/*
 * Perhitungan yang SAMA dengan dashboard web (backend-fastapi/app/utils.py weekly_stats &
 * analytics_service.compute_gamification), supaya angka di HP dan di web selalu cocok.
 * Tanpa library Android → diuji oleh CoreSelfTest.kt.
 */

val WIB: ZoneId = ZoneId.of("Asia/Jakarta")

data class DayStat(val date: LocalDate, val dayLabel: String, val focusMin: Double, val sessions: Int, val completed: Int)

data class WeeklyStats(
    val days: List<DayStat>,
    val todayFocusMin: Double,
    val dailyGoalMin: Int,
    val todayGoalPct: Double,
    val todayCompleted: Int,
    val weekFocusMin: Double,
    val weekSessions: Int,
    val weekCompletionPct: Double,
)

data class Gamification(val currentStreak: Int, val longestStreak: Int, val focusScore: Int, val badges: List<String>)

object Stats {
    private val HARI = listOf("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min")

    fun dateOf(epochSec: Long): LocalDate = Instant.ofEpochSecond(epochSec).atZone(WIB).toLocalDate()

    fun weekly(sessions: List<Session>, dailyGoalMin: Int, today: LocalDate, days: Int = 7): WeeklyStats {
        val dayList = (days - 1 downTo 0).map { today.minusDays(it.toLong()) }
        val focus = HashMap<LocalDate, Double>()
        val count = HashMap<LocalDate, Int>()
        val done = HashMap<LocalDate, Int>()
        for (s in sessions) {
            val d = dateOf(s.startTs)
            if (d in dayList) {
                focus[d] = (focus[d] ?: 0.0) + s.focusS / 60.0
                count[d] = (count[d] ?: 0) + 1
                if (s.completed) done[d] = (done[d] ?: 0) + 1
            }
        }
        val rows = dayList.map { d ->
            DayStat(d, HARI[d.dayOfWeek.value - 1], round1(focus[d] ?: 0.0), count[d] ?: 0, done[d] ?: 0)
        }
        val total = rows.sumOf { it.sessions }
        val completed = rows.sumOf { it.completed }
        val todayMin = rows.last().focusMin
        return WeeklyStats(
            days = rows,
            todayFocusMin = todayMin,
            dailyGoalMin = dailyGoalMin,
            todayGoalPct = if (dailyGoalMin > 0) round1(min(100.0, todayMin / dailyGoalMin * 100)) else 0.0,
            todayCompleted = rows.last().completed,
            weekFocusMin = round1(rows.sumOf { it.focusMin }),
            weekSessions = total,
            weekCompletionPct = if (total > 0) round1(completed.toDouble() / total * 100) else 0.0,
        )
    }

    /** sessions harus urut dari yang paling lama (Session.listFrom sudah begitu). */
    fun gamification(sessions: List<Session>, today: LocalDate, totalPages: Int = 0): Gamification {
        if (sessions.isEmpty()) return Gamification(0, 0, 0, emptyList())
        val completed = sessions.filter { it.completed }
        val dates = completed.map { dateOf(it.startTs) }.toSortedSet().toList()
        var longest = 0
        var cur = 0
        var prev: LocalDate? = null
        for (d in dates) {
            cur = if (prev != null && prev.plusDays(1) == d) cur + 1 else 1
            longest = max(longest, cur)
            prev = d
        }
        val current = if (dates.isNotEmpty() && !dates.last().plusDays(1).isBefore(today)) cur else 0

        val recent = sessions.takeLast(14)
        val compRate = recent.count { it.completed }.toDouble() / recent.size
        val avgLifts = recent.sumOf { it.dockLiftCount }.toDouble() / recent.size
        val avgAway = recent.sumOf { it.awayCount }.toDouble() / recent.size
        // round() Kotlin = pembulatan "half-even" sama dengan round() Python
        val score = round(compRate * 75 + max(0.0, 15 - avgLifts * 5) + max(0.0, 10 - avgAway * 3)).toInt().coerceIn(0, 100)

        val badges = buildList {
            if (completed.isNotEmpty()) add("First Focus")
            if (longest >= 7) add("7-Day Streak")
            if (completed.count { it.dockLiftCount == 0 } >= 5) add("Anti Angkat HP")
            if (totalPages >= 100) add("Bookworm 100")
        }
        return Gamification(current, longest, score, badges)
    }

    /** Sama dengan round(x, 1) di Python: memakai nilai biner persis + pembulatan half-even. */
    private fun round1(x: Double): Double = java.math.BigDecimal(x).setScale(1, java.math.RoundingMode.HALF_EVEN).toDouble()
}

// ---------- Teks & format ----------
object Fmt {
    private val HARI_PANJANG = listOf("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
    private val BULAN = listOf("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
        "September", "Oktober", "November", "Desember")

    fun greeting(hour: Int): String = when {
        hour < 11 -> "Selamat pagi"
        hour < 15 -> "Selamat siang"
        hour < 18 -> "Selamat sore"
        else -> "Selamat malam"
    }

    fun longDate(d: LocalDate): String = "${HARI_PANJANG[d.dayOfWeek.value - 1]}, ${d.dayOfMonth} ${BULAN[d.monthValue - 1]} ${d.year}"

    fun timer(sec: Long?): String {
        if (sec == null || sec < 0) return "--:--"
        return "%02d:%02d".format(sec / 60, sec % 60)
    }

    fun sessionTime(epochSec: Long): String {
        val z: ZonedDateTime = Instant.ofEpochSecond(epochSec).atZone(WIB)
        return "%d %s · %02d:%02d".format(z.dayOfMonth, BULAN[z.monthValue - 1].take(3), z.hour, z.minute)
    }

    fun ago(nowMs: Long, thenMs: Long): String {
        if (thenMs <= 0) return "belum pernah"
        val s = ((nowMs - thenMs) / 1000).coerceAtLeast(0)
        return when {
            s < 60 -> "$s detik lalu"
            s < 3600 -> "${s / 60} menit lalu"
            s < 86400 -> "${s / 3600} jam lalu"
            else -> "${s / 86400} hari lalu"
        }
    }

    val STATE_LABEL = mapOf(
        "FOCUS" to "Sesi berjalan", "AWAY" to "Timer dijeda", "READY" to "Siap · HP di dock", "IDLE" to "Menunggu HP",
        "SELESAI" to "Sesi tuntas", "END_PAKSA" to "Sesi dihentikan", "DITINGGAL" to "Sesi ditinggal",
    )
    val EVENT_LABEL = mapOf(
        "SESSION_START" to "Sesi dimulai", "AWAY_START" to "Pergi dari meja", "AWAY_END" to "Kembali ke meja",
        "TIMER_PAUSE" to "Timer dijeda", "DOCK_LIFTED" to "HP diangkat dari dock", "DOCK_RETURNED" to "HP kembali ke dock",
        "SESSION_END" to "Sesi selesai", "START_REJECTED" to "Mulai ditolak (HP belum di dock)",
    )
    val RESULT_LABEL = mapOf("SELESAI" to "Tuntas", "END_PAKSA" to "Dihentikan", "DITINGGAL" to "Ditinggal")
    val CLASS_TITLE = mapOf(
        "OPTIMAL_FOCUS" to "Fokus Optimal", "LOW_LIGHT_RISK" to "Cahaya Kurang",
        "DISTRACTED" to "Terganggu", "AWAY" to "Meninggalkan Meja",
    )
    val SOURCE_LABEL = mapOf("edge_impulse" to "Edge Impulse di ESP32", "mqtt_live" to "model di server", "simulation" to "Mode Simulasi")
    val END_TAGS = listOf("Capek", "Ada urusan", "HP penting", "Materi sulit", "Lingkungan ramai", "Lainnya")
}

// ---------- Perintah ke lampu (cmd/{kode}/{id}) ----------
object Commands {
    const val MIN_DURATION = 1
    const val MAX_DURATION = 180

    fun start(uid: String, nowMs: Long, durationMin: Int?): Map<String, Any> = buildMap {
        put("action", "start"); put("by", uid); put("ts", nowMs)
        if (durationMin != null) put("duration_min", durationMin.coerceIn(MIN_DURATION, MAX_DURATION))
    }

    fun stop(uid: String, nowMs: Long): Map<String, Any> = mapOf("action" to "stop", "by" to uid, "ts" to nowMs)

    fun setDuration(uid: String, nowMs: Long, durationMin: Int): Map<String, Any> = mapOf(
        "action" to "set_duration", "by" to uid, "ts" to nowMs,
        "duration_min" to durationMin.coerceIn(MIN_DURATION, MAX_DURATION),
    )

    fun setMode(uid: String, nowMs: Long, demo: Boolean): Map<String, Any> =
        mapOf("action" to "set_mode", "by" to uid, "ts" to nowMs, "demo" to demo)

    /** Alasan tombol perintah dinonaktifkan (null = boleh dikirim). */
    fun blockedReason(bridge: BridgeStatus, nowMs: Long, hasDevice: Boolean): String? = when {
        !hasDevice -> "Belum ada lampu. Scan QR di bawah lampu dulu."
        !bridge.isAlive(nowMs) -> "Server FocusLamp sedang tidak aktif. Coba lagi sebentar lagi atau hubungi admin."
        !bridge.mqttConnected -> "Server belum tersambung ke lampu. Tunggu sebentar."
        else -> null
    }
}

// ---------- Validasi form ----------
object Validate {
    private val EMAIL = Regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$")
    private val USERNAME = Regex("^[a-z0-9_-]{3,40}$")

    fun email(v: String): String? = if (EMAIL.matches(v.trim())) null else "Format email tidak valid."
    fun username(v: String): String? = if (USERNAME.matches(v.trim().lowercase())) null
        else "Username 3–40 karakter: huruf kecil, angka, garis bawah, atau strip."

    /** Kolom masuk: boleh email atau username. */
    fun login(v: String): String? = when {
        v.isBlank() -> "Isi email atau username."
        LoginId.isEmail(v) -> email(v)
        LoginId.key(v) == null -> "Username tidak dikenal. Periksa lagi, atau masuk pakai email."
        else -> null
    }
    fun password(v: String): String? = if (v.length >= 6) null else "Password minimal 6 karakter."
    fun goal(v: Int): String? = if (v in 10..600) null else "Target harian 10–600 menit."
}

/**
 * Masuk pakai email ATAU username.
 * Firebase Auth hanya menerima email, jadi username dicari dulu di login_names/{username} -> email.
 * Kunci sama dengan safe_key() di server (titik dll. diganti garis bawah) supaya akun lama dari web tetap ketemu.
 */
object LoginId {
    private val KEY = Regex("^[a-z0-9_-]{3,40}$")

    fun normalize(v: String): String = v.trim().lowercase()
    fun isEmail(v: String): Boolean = "@" in v

    /** Kunci login_names untuk username, atau null bila bentuknya pasti tidak mungkin terdaftar. */
    fun key(v: String): String? {
        val k = ".$#[]/".fold(normalize(v)) { acc, ch -> acc.replace(ch, '_') }
        return k.takeIf { KEY.matches(it) }
    }

    /** Samarkan email saat ditampilkan (misal setelah lupa password lewat username): an***@gmail.com. */
    fun mask(email: String): String {
        val at = email.indexOf('@')
        if (at <= 0) return email
        return email.take(minOf(2, at)) + "***" + email.substring(at)
    }
}
