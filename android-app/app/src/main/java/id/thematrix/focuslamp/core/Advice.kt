package id.thematrix.focuslamp.core

import java.time.Instant
import java.time.LocalDate
import kotlin.math.ceil
import kotlin.math.floor

/*
 * "Saran untukmu" di Beranda: hari apa sebaiknya belajar, berapa menit, sekitar jam berapa.
 * Dihitung dari riwayat sesi milik pengguna sendiri (makin sering dipakai, makin pas).
 * Rumusnya KEMBAR dengan backend-fastapi/app/services/analytics_service.py (jadwal_per_hari),
 * dan kasus ujinya sama (CoreSelfTest.kt <-> tests/test_saran_user.py).
 */

data class DayAdvice(val day: String, val sessions: Int, val enough: Boolean, val minutes: Int?, val hour: Int?, val donePct: Int?)

data class Schedule(
    val ok: Boolean,
    val message: String,
    val days: List<DayAdvice>,
    val generalMinutes: Int?,
    val generalHour: Int?,
    val bestDay: String?,
    val lines: List<String>,
)

object Advice {
    val HARI = listOf("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
    const val WINDOW_DAYS = 56L
    const val MIN_PER_DAY = 2
    const val MIN_TOTAL = 3

    /** Durasi kelipatan 5 yang berhasil dicapai di setidaknya 60% sesi. */
    fun safeMinutes(achievedMin: List<Double>): Int {
        val sorted = achievedMin.sortedDescending()
        val k = maxOf(1, ceil(0.6 * sorted.size).toInt())
        val v = sorted[k - 1]
        return (floor(v / 5.0) * 5).toInt().coerceIn(5, 120)
    }

    fun bestHour(hours: List<Int>, done: List<Boolean>): Int {
        val pick = hours.filterIndexed { i, _ -> done[i] }.ifEmpty { hours }
        return pick.groupingBy { it }.eachCount().entries.sortedWith(compareBy({ -it.value }, { it.key })).first().key
    }

    fun schedule(sessions: List<Session>, today: LocalDate): Schedule {
        val from = today.minusDays(WINDOW_DAYS)
        val list = sessions.filter { !it.isDemo && !Stats.dateOf(it.startTs).isBefore(from) }
        if (list.size < MIN_TOTAL) {
            return Schedule(false, "Saran per hari muncul setelah minimal $MIN_TOTAL sesi belajar (sekarang ${list.size}).",
                emptyList(), null, null, null, emptyList())
        }
        fun hourOf(s: Session) = Instant.ofEpochSecond(s.startTs).atZone(WIB).hour
        val genMin = safeMinutes(list.map { it.focusS / 60.0 })
        val genHour = bestHour(list.map { hourOf(it) }, list.map { it.completed })

        val days = HARI.mapIndexed { i, name ->
            val x = list.filter { Stats.dateOf(it.startTs).dayOfWeek.value - 1 == i }
            if (x.size >= MIN_PER_DAY) {
                val done = x.map { it.completed }
                DayAdvice(name, x.size, true, safeMinutes(x.map { it.focusS / 60.0 }), bestHour(x.map { hourOf(it) }, done),
                    java.math.BigDecimal(100.0 * done.count { it } / x.size).setScale(0, java.math.RoundingMode.HALF_EVEN).toInt())
            } else DayAdvice(name, x.size, false, null, null, null)
        }
        val ready = days.filter { it.enough }
        val lines = ready.map { "${it.day}: belajar ${it.minutes} menit, sekitar jam %02d.00.".format(it.hour) }.toMutableList()
        if (ready.size < 7) lines += "Hari lain: mulai dengan $genMin menit sekitar jam %02d.00 sampai datanya cukup.".format(genHour)
        val best = ready.sortedWith(compareBy({ -(it.donePct ?: 0) }, { -it.sessions })).firstOrNull()?.day
        return Schedule(true, "", days, genMin, genHour, best, lines)
    }

    /** Satu tips singkat dari kebiasaan terakhir, dalam bahasa sehari-hari (tanpa istilah sensor). */
    fun tip(sessions: List<Session>): String? {
        val recent = sessions.filter { !it.isDemo }.takeLast(7)
        if (recent.size < 3) return null
        val lifts = recent.sumOf { it.dockLiftCount }.toDouble() / recent.size
        val away = recent.sumOf { it.awayCount }.toDouble() / recent.size
        val done = recent.count { it.completed }.toDouble() / recent.size
        return when {
            lifts >= 1.0 -> "HP-mu cukup sering diangkat saat sesi. Biarkan HP di dock sampai timer selesai, ya."
            away >= 1.0 -> "Kamu sering meninggalkan meja. Siapkan minum dan alat tulis sebelum mulai."
            done < 0.5 -> "Banyak sesi berhenti di tengah jalan. Coba durasi yang lebih pendek dulu."
            done >= 0.8 -> "Mantap, sebagian besar sesimu tuntas. Coba tambah 5 menit pelan-pelan."
            else -> null
        }
    }
}
