package id.thematrix.focuslamp.core

/*
 * Uji logika inti tanpa Android & tanpa library tambahan.
 * Dijalankan dengan kotlinc (lihat android-app/README.md) atau lewat fungsi main() ini.
 */

/** Satu kasus pembanding: data sesi + angka yang dihitung server Python (tests/stat_cases.txt). */
data class Case(val s: List<Session>, val goal: Int, val today: Double, val pct: Double, val wSess: Int, val wComp: Double,
                val wFocus: Double, val days: List<Double>, val streak: Int, val longest: Int, val score: Int, val badges: Int)

/** Baca stat_cases.txt: baris 1 = tanggal "hari ini" saat kasus dibuat, baris lain = sesi|hasil server. */
fun parseCases(lines: List<String>): Pair<java.time.LocalDate, List<Case>> {
    val rows = lines.filter { it.isNotBlank() }
    val today = java.time.LocalDate.parse(rows[0])
    val cases = rows.drop(1).map { ln ->
        val p = ln.split("|")
        val ses = if (p[0].isBlank()) emptyList() else p[0].split(";").map { r ->
            val f = r.split(",")
            Session(f[0], "fl-01", f[1].toLong(), f[2].toLong(), f[3].toLong(), f[4].toLong(), f[5], "x", f[6].toInt(), f[7].toInt(), null, false)
        }
        Case(ses, p[1].toInt(), p[2].toDouble(), p[3].toDouble(), p[4].toInt(), p[5].toDouble(), p[6].toDouble(),
            p[7].split(",").map { it.toDouble() }, p[8].toInt(), p[9].toInt(), p[10].toInt(), p[11].toInt())
    }
    return today to cases
}

private var total = 0
private var gagal = 0

private fun cek(nama: String, ok: Boolean, info: () -> String = { "" }) {
    total++
    if (!ok) {
        gagal++
        println("GAGAL : $nama ${info()}")
    }
}

private fun approx(a: Double, b: Double) = kotlin.math.abs(a - b) < 1e-9

fun runCoreSelfTest(extraCases: List<Case> = emptyList(), today: java.time.LocalDate = java.time.LocalDate.now(WIB)): Boolean {
    total = 0
    gagal = 0
    // --- Membaca data live persis seperti yang ditulis jembatan (angka bulat dari Firebase = Long) ---
    val now = 1_800_000_000_000L
    val raw: Map<String, Any?> = mapOf(
        "device_code" to "fl-01", "online" to true, "state" to "FOCUS", "in_session" to true,
        "updated_at_ms" to now - 2_000L, "bridge" to "Laptop Demo", "mqtt" to mapOf("connected" to true),
        "telemetry" to mapOf("distance_cm" to 56.2, "distance_std" to 0.8, "light_pct" to 71L, "dock" to true,
            "remaining_s" to 1490L, "paused" to false),
        "status" to mapOf("target_s" to 1500L),
        "prediction" to mapOf("label" to "OPTIMAL_FOCUS", "confidence" to 0.93, "source" to "mqtt_live",
            "model_name" to "RandomForest", "actuator" to mapOf("oled_text" to "FOKUS OPTIMAL")),
        "recent_events" to listOf(mapOf("type" to "SESSION_START", "by" to "tombol", "_recv_wib" to "2026-11-29 20:00:01")),
    )
    val live = LiveState.from("fl-01", raw)!!
    cek("live: online saat data segar", live.isOnline(now))
    cek("live: offline bila data basi > 15 dtk", !live.isOnline(now + 20_000L))
    cek("live: sensor terbaca", live.distanceCm == 56.2 && live.lightPct == 71 && live.dock == true)
    cek("live: target dari status", live.targetS == 1500L)
    cek("live: prediksi", live.prediction?.label == "OPTIMAL_FOCUS" && live.prediction?.oledText == "FOKUS OPTIMAL")
    cek("live: timer dihitung mundur di HP", live.displayRemainingS(now) == 1488L) { "${live.displayRemainingS(now)}" }
    cek("live: hitung mundur dibatasi 10 dtk", live.displayRemainingS(now + 60_000L) == 1480L)
    cek("live: event", live.events.single().type == "SESSION_START" && live.events.single().timeWib == "20:00:01")
    val paused = LiveState.from("fl-01", raw + ("state" to "AWAY"))!!
    cek("live: timer tidak jalan saat dijeda", paused.displayRemainingS(now) == 1490L)
    // Firebase kadang mengubah list menjadi map {"0":..}
    val asMapEvents = LiveState.from("fl-01", raw + ("recent_events" to mapOf("1" to mapOf("type" to "B"), "0" to mapOf("type" to "A"))))!!
    cek("live: list berbentuk map tetap urut", asMapEvents.events.map { it.type } == listOf("A", "B"))
    cek("live: data kosong → null", LiveState.from("x", null) == null && LiveState.from("x", "aneh") == null)
    val minimal = LiveState.from("fl-01", mapOf("online" to false))!!
    cek("live: data minim tidak crash", !minimal.isOnline(now) && minimal.displayRemainingS(now) == null)

    // --- Jembatan ---
    val br = BridgeStatus.from(mapOf("online" to true, "name" to "Streamlit Cloud", "mqtt_connected" to true,
        "last_seen_ms" to now - 30_000L, "stale_after_sec" to 45L))
    cek("jembatan: hidup", br.isAlive(now))
    cek("jembatan: mati bila tidak memberi kabar", !br.isAlive(now + 20_000L))
    cek("jembatan: offline eksplisit", !br.copy(online = false).isAlive(now))
    cek("jembatan: kosong", !BridgeStatus.from(null).isAlive(now))

    // --- Perintah ---
    val st = Commands.start("u1", now, 25)
    cek("perintah: start", st == mapOf("action" to "start", "by" to "u1", "ts" to now, "duration_min" to 25))
    cek("perintah: durasi dibatasi", Commands.setDuration("u1", now, 999)["duration_min"] == 180 &&
        Commands.start("u1", now, 0)["duration_min"] == 1)
    cek("perintah: start tanpa durasi", !Commands.start("u1", now, null).containsKey("duration_min"))
    cek("perintah: diblok tanpa lampu", Commands.blockedReason(br, now, false)!!.contains("Scan QR"))
    cek("perintah: diblok jembatan mati", Commands.blockedReason(BridgeStatus.NONE, now, true)!!.contains("tidak aktif"))
    cek("perintah: diblok MQTT putus", Commands.blockedReason(br.copy(mqttConnected = false), now, true)!!.contains("tersambung ke lampu"))
    cek("perintah: boleh", Commands.blockedReason(br, now, true) == null)

    // --- Profil, sesi, chat ---
    val p = Profile.from("u1", mapOf("email" to "a@b.c", "username" to "andi", "full_name" to "Andi Pratama", "daily_goal_min" to 90L))!!
    cek("profil", p.firstName == "Andi" && p.dailyGoalMin == 90 && p.role == "user" && p.isActive)
    cek("profil kosong", Profile.from("u1", null) == null)
    val ses = Session.listFrom(mapOf("b" to mapOf("start_ts" to 200L, "focus_s" to 600L, "result" to "SELESAI"),
        "a" to mapOf("start_ts" to 100L, "focus_s" to 300L, "result" to "END_PAKSA")))
    cek("sesi diurutkan", ses.map { it.id } == listOf("a", "b") && ses[1].completed && ses[0].focusMin == 5.0)
    val hist = Chat.historyFrom(mapOf("p2" to mapOf("prompt" to "q2", "reply" to "a2", "provider" to "gemini:x"),
        "p1" to mapOf("prompt" to "q1", "reply" to "a1")))
    cek("chat: urutan & gelembung", hist.map { it.text } == listOf("q1", "a1", "q2", "a2") && hist[0].fromUser && !hist[1].fromUser)
    cek("chat: label sumber", Chat.providerLabel("gemini:gemini-3.5-flash-lite") == "Gemini" && Chat.providerLabel("fallback").isNotEmpty())
    cek("chat: pertanyaan dipotong 500", (Chat.request("x".repeat(900), now, "fl-01")["question"] as String).length == 500)
    cek("chat: kosong ditolak", runCatching { Chat.request("   ", now, null) }.isFailure)
    cek("chat: tanpa lampu", !Chat.request("hai", now, null).containsKey("device_code"))

    // --- Validasi & format ---
    cek("validasi", Validate.email("a@b.co") == null && Validate.email("ab.co") != null &&
        Validate.username("Andi_01") == null && Validate.username("a b") != null && Validate.password("12345") != null)
    cek("masuk pakai username", Validate.login("andi_01") == null && Validate.login("a@b.co") == null &&
        Validate.login("a@b") != null && Validate.login("") != null && Validate.login("a b") != null &&
        Validate.username("andi.p") != null)                       // titik tidak boleh jadi kunci Firebase
    cek("kunci login_names = safe_key server", LoginId.key(" Andi_01 ") == "andi_01" && LoginId.key("andi.p") == "andi_p" &&
        LoginId.key("ab") == null && LoginId.isEmail("x@y.z") && !LoginId.isEmail("andi"))
    cek("email disamarkan", LoginId.mask("andi@gmail.com") == "an***@gmail.com" && LoginId.mask("a@b.co") == "a***@b.co")
    cek("format timer", Fmt.timer(1490) == "24:50" && Fmt.timer(null) == "--:--")
    cek("sapaan", Fmt.greeting(7) == "Selamat pagi" && Fmt.greeting(20) == "Selamat malam")

    // --- Timer bebas ---
    cek("timer: isian bebas", TimerChoice.parse("7") == 7 && TimerChoice.parse("0") == null && TimerChoice.parse("181") == null &&
        TimerChoice.parse("abc") == null && TimerChoice.error("") != null && TimerChoice.error("11") == null)

    // --- Kunci layar: terkunci saat sesi, lepas otomatis saat waktu habis, tombol darurat ---
    fun liveAt(inSession: Boolean, remaining: Long?, updated: Long) = LiveState("fl-01", true, if (inSession) "FOCUS" else "READY",
        inSession, false, remaining, 1500, null, null, null, true, null, updated, "Laptop", true, emptyList())
    val t0 = 1_800_000_000_000L
    val sesi = liveAt(true, 600, t0)
    cek("kunci: sesi berjalan -> terkunci", FocusLock.shouldLock(sesi, t0 + 5_000, false))
    cek("kunci: tidak sesi -> lepas", !FocusLock.shouldLock(liveAt(false, 600, t0), t0, false) && !FocusLock.shouldLock(null, t0, false))
    cek("kunci: darurat -> lepas", !FocusLock.shouldLock(sesi, t0, true))
    cek("kunci: lepas otomatis setelah sisa waktu + 1 menit", FocusLock.shouldLock(sesi, t0 + 660_000, false) &&
        !FocusLock.shouldLock(sesi, t0 + 660_001, false) && FocusLock.expired(sesi, t0 + 700_000))
    cek("kunci: sisa tidak diketahui -> maks 3 jam", FocusLock.deadlineMs(liveAt(true, null, t0).copy(targetS = null)) == t0 + 3 * 3_600_000L)

    // --- QR lampu ---
    val qr = Pairing.parse("focuslamp://pair?d=fl-01&k=FL-01-3F9A12BC")
    cek("qr: dibaca", qr == PairCode("fl-01", "FL-01-3F9A12BC"))
    cek("qr: bukan QR FocusLamp ditolak", Pairing.parse("https://contoh.com") == null && Pairing.parse(null) == null &&
        Pairing.parse("focuslamp://pair?d=../x&k=FL-01-3F9A12BC") == null && Pairing.parse("focuslamp://pair?d=fl-01") == null)
    cek("qr: permintaan", Pairing.request(qr!!, now) == mapOf("device_code" to "fl-01", "secret" to "FL-01-3F9A12BC", "ts" to now))
    val cs = ClaimStatus.from(mapOf("status" to "waiting_dock", "message" to "Taruh HP", "expires_ms" to now + 90_500, "device_code" to "fl-01"))
    cek("qr: status menunggu dock", cs!!.waiting && cs.secondsLeft(now) == 90 && ClaimStatus.from(null) == null)
    cek("pemberitahuan terbaru", Notice.latest(mapOf("a" to mapOf("message" to "lama", "ts" to 1), "b" to mapOf("message" to "baru", "ts" to 9)))?.message == "baru")

    // --- Saran per hari: kasus SAMA dengan backend tests/test_saran_user.py ---
    val wib = java.time.ZoneId.of("Asia/Jakarta")
    val senin = java.time.ZonedDateTime.of(2026, 11, 2, 19, 10, 0, 0, wib)
    val contoh = mutableListOf<Session>()
    for (minggu in 0 until 3) for ((hari, menit, hasil, jam) in listOf(
        listOf(0, 25, "SELESAI", 19), listOf(0, 25, "SELESAI", 20), listOf(5, 10, "END_PAKSA", 9),
        listOf(5, 15, "SELESAI", 9), listOf(2, 20, "SELESAI", 16))) {
        val t = senin.withHour(jam as Int).plusDays(7L * minggu + (hari as Int)).toEpochSecond()
        contoh += Session("s${contoh.size}", "fl-01", t, t, 1500, (menit as Int) * 60L, hasil as String, "x", 0, 0, null, false)
    }
    contoh += Session("demo", "fl-01", senin.toEpochSecond(), 0, 60, 60, "SELESAI", "x", 0, 0, null, true)
    val jd = Advice.schedule(contoh, java.time.LocalDate.of(2026, 11, 30))
    val byDay = jd.days.associateBy { it.day }
    cek("saran per hari = server", jd.ok && jd.generalMinutes == 20 && jd.generalHour == 9 &&
        byDay["Senin"]!!.let { it.minutes == 25 && it.hour == 19 && it.sessions == 6 } &&
        byDay["Sabtu"]!!.let { it.minutes == 10 && it.hour == 9 && it.donePct == 50 } &&
        byDay["Rabu"]!!.minutes == 20 && !byDay["Selasa"]!!.enough && jd.bestDay == "Senin" &&
        jd.lines.first() == "Senin: belajar 25 menit, sekitar jam 19.00." && jd.lines.last().startsWith("Hari lain: mulai dengan 20 menit")) { "$jd" }
    cek("saran: data belum cukup", !Advice.schedule(contoh.take(2), java.time.LocalDate.of(2026, 11, 30)).ok)

    // --- Statistik: harus identik dengan rumus server (kasus dibuat dari Python) ---
    for ((i, c) in extraCases.withIndex()) {
        val w = Stats.weekly(c.s, c.goal, today)
        val g = Stats.gamification(c.s, today)
        cek("statistik #$i", approx(w.todayFocusMin, c.today) && approx(w.todayGoalPct, c.pct) && w.weekSessions == c.wSess &&
            approx(w.weekCompletionPct, c.wComp) && approx(w.weekFocusMin, c.wFocus) &&
            w.days.map { it.focusMin }.zip(c.days).all { (a, b) -> approx(a, b) }) {
            "kotlin=(${w.todayFocusMin}, ${w.todayGoalPct}, ${w.weekSessions}, ${w.weekCompletionPct}, ${w.weekFocusMin}) " +
                "server=(${c.today}, ${c.pct}, ${c.wSess}, ${c.wComp}, ${c.wFocus})"
        }
        cek("gamifikasi #$i", g.currentStreak == c.streak && g.longestStreak == c.longest && g.focusScore == c.score &&
            g.badges.size == c.badges) { "kotlin=$g server=(${c.streak}, ${c.longest}, ${c.score}, ${c.badges})" }
    }

    println("${total - gagal}/$total cek logika inti lolos")
    return gagal == 0
}
