package id.thematrix.focuslamp.core

/*
 * Model data FocusLamp + cara membacanya dari Firebase Realtime Database.
 *
 * Firebase (DataSnapshot.getValue()) mengembalikan Map<String, Any?>, Long, Double, Boolean, String, atau List.
 * Semua pembacaan di sini toleran: data yang hilang/aneh diganti nilai bawaan, jadi aplikasi tidak crash.
 * File ini TIDAK memakai library Android, sehingga bisa diuji di komputer biasa (lihat CoreSelfTest.kt).
 */

// ---------- Pembantu membaca Map dari Firebase ----------
@Suppress("UNCHECKED_CAST")
fun Any?.asMap(): Map<String, Any?> = (this as? Map<String, Any?>) ?: emptyMap()

fun Map<String, Any?>.str(key: String, default: String = ""): String = this[key]?.toString() ?: default
fun Map<String, Any?>.strOrNull(key: String): String? = this[key]?.toString()?.takeIf { it.isNotBlank() }
fun Map<String, Any?>.num(key: String): Double? = when (val v = this[key]) {
    is Number -> v.toDouble()
    is String -> v.toDoubleOrNull()
    else -> null
}
fun Map<String, Any?>.long(key: String, default: Long = 0L): Long = num(key)?.toLong() ?: default
fun Map<String, Any?>.int(key: String, default: Int = 0): Int = num(key)?.toInt() ?: default
fun Map<String, Any?>.bool(key: String, default: Boolean = false): Boolean = when (val v = this[key]) {
    is Boolean -> v
    is Number -> v.toInt() != 0
    is String -> v.equals("true", true) || v == "1"
    else -> default
}

/** Firebase menyimpan list sebagai Map {"0": .., "1": ..} atau List; keduanya diterima. */
fun Any?.asList(): List<Any?> = when (this) {
    is List<*> -> this
    is Map<*, *> -> this.entries.sortedBy { it.key.toString().toIntOrNull() ?: Int.MAX_VALUE }.map { it.value }
    else -> emptyList()
}

// ---------- Profil & perangkat ----------
data class Profile(
    val uid: String,
    val email: String,
    val username: String,
    val fullName: String,
    val role: String,
    val isActive: Boolean,
    val dailyGoalMin: Int,
) {
    val firstName: String get() = fullName.trim().split(" ").firstOrNull()?.takeIf { it.isNotBlank() } ?: username

    companion object {
        fun from(uid: String, raw: Any?): Profile? {
            val m = raw.asMap()
            if (m.isEmpty()) return null
            return Profile(
                uid = uid,
                email = m.str("email"),
                username = m.str("username"),
                fullName = m.strOrNull("full_name") ?: m.str("username"),
                role = m.str("role", "user"),
                isActive = m.bool("is_active", true),
                dailyGoalMin = m.int("daily_goal_min", 60).coerceIn(10, 600),
            )
        }
    }
}

data class Device(val code: String, val name: String, val lastState: String, val isDemo: Boolean, val lastSeenAt: String) {
    companion object {
        fun from(code: String, raw: Any?): Device {
            val m = raw.asMap()
            return Device(
                code = code,
                name = m.strOrNull("name") ?: "FocusLamp ($code)",
                lastState = m.strOrNull("last_state") ?: "IDLE",
                isDemo = m.bool("is_demo_mode"),
                lastSeenAt = m.strOrNull("last_seen_at") ?: "-",
            )
        }
    }
}

// ---------- Data live lampu (live/{kode}) ----------
data class Prediction(val label: String, val confidence: Double, val source: String, val modelName: String, val oledText: String)

data class LiveEvent(val type: String, val by: String, val timeWib: String)

data class LiveState(
    val code: String,
    val reportedOnline: Boolean,
    val state: String?,
    val inSession: Boolean,
    val paused: Boolean,
    val remainingS: Long?,
    val targetS: Long?,
    val distanceCm: Double?,
    val distanceStd: Double?,
    val lightPct: Int?,
    val dock: Boolean?,
    val prediction: Prediction?,
    val updatedAtMs: Long,
    val bridge: String,
    val mqttConnected: Boolean,
    val events: List<LiveEvent>,
) {
    /** Lampu dianggap online bila jembatan melaporkan online DAN datanya masih segar. */
    fun isOnline(nowMs: Long, staleSec: Int = LIVE_STALE_SEC): Boolean =
        reportedOnline && updatedAtMs > 0 && nowMs - updatedAtMs <= staleSec * 1000L

    /** Sisa waktu yang dihitung mundur di HP di antara kiriman data (data lampu datang tiap 2–3 detik). */
    fun displayRemainingS(nowMs: Long): Long? {
        val r = remainingS ?: return null
        if (state != "FOCUS" || paused || updatedAtMs <= 0) return r
        val passed = ((nowMs - updatedAtMs) / 1000L).coerceIn(0L, 10L) // jangan menebak terlalu jauh
        return (r - passed).coerceAtLeast(0L)
    }

    companion object {
        const val LIVE_STALE_SEC = 15

        fun from(code: String, raw: Any?): LiveState? {
            val m = raw.asMap()
            if (m.isEmpty()) return null
            val tele = m["telemetry"].asMap()
            val status = m["status"].asMap()
            val predRaw = m["prediction"].asMap()
            val pred = if (predRaw.isEmpty()) null else Prediction(
                label = predRaw.str("label"),
                confidence = predRaw.num("confidence") ?: 0.0,
                source = predRaw.str("source"),
                modelName = predRaw.str("model_name"),
                oledText = predRaw["actuator"].asMap().str("oled_text"),
            )
            fun pick(key: String): Any? = tele[key] ?: status[key]
            val merged = mapOf(
                "remaining_s" to pick("remaining_s"), "target_s" to (status["target_s"] ?: tele["target_s"]),
                "paused" to pick("paused"),
            )
            val state = m.strOrNull("state")?.uppercase()
            return LiveState(
                code = code,
                reportedOnline = m.bool("online"),
                state = state,
                inSession = m.bool("in_session", state == "FOCUS" || state == "AWAY"),
                paused = merged.bool("paused", state == "AWAY"),
                remainingS = merged.num("remaining_s")?.toLong(),
                targetS = merged.num("target_s")?.toLong()?.takeIf { it > 0 },
                distanceCm = tele.num("distance_cm"),
                distanceStd = tele.num("distance_std"),
                lightPct = tele.num("light_pct")?.toInt(),
                dock = if (tele.containsKey("dock")) tele.bool("dock") else null,
                prediction = pred,
                updatedAtMs = m.long("updated_at_ms"),
                bridge = m.str("bridge"),
                mqttConnected = m["mqtt"].asMap().bool("connected"),
                events = m["recent_events"].asList().map {
                    val e = it.asMap()
                    LiveEvent(type = e.str("type"), by = e.str("by"), timeWib = e.str("_recv_wib").takeLast(8))
                },
            )
        }
    }
}

// ---------- Status jembatan (bridge/status) ----------
data class BridgeStatus(val online: Boolean, val name: String, val mqttConnected: Boolean, val lastSeenMs: Long, val staleAfterSec: Int) {
    /** Jembatan hidup bila menyatakan online dan masih memberi kabar dalam batas waktu. */
    fun isAlive(nowMs: Long): Boolean = online && lastSeenMs > 0 && nowMs - lastSeenMs <= staleAfterSec * 1000L

    companion object {
        val NONE = BridgeStatus(false, "", false, 0L, 45)
        fun from(raw: Any?): BridgeStatus {
            val m = raw.asMap()
            if (m.isEmpty()) return NONE
            return BridgeStatus(
                online = m.bool("online"),
                name = m.str("name"),
                mqttConnected = m.bool("mqtt_connected"),
                lastSeenMs = m.long("last_seen_ms"),
                staleAfterSec = m.int("stale_after_sec", 45).coerceAtLeast(15),
            )
        }
    }
}

// ---------- Riwayat sesi (sessions/{uid}) ----------
data class Session(
    val id: String,
    val deviceCode: String,
    val startTs: Long,
    val endTs: Long,
    val targetS: Long,
    val focusS: Long,
    val result: String,
    val endReason: String,
    val awayCount: Int,
    val dockLiftCount: Int,
    val userEndTag: String?,
    val isDemo: Boolean,
) {
    val completed: Boolean get() = result == "SELESAI"
    val focusMin: Double get() = focusS / 60.0
    val targetMin: Double get() = targetS / 60.0

    companion object {
        fun from(id: String, raw: Any?): Session {
            val m = raw.asMap()
            return Session(
                id = id,
                deviceCode = m.str("device_code"),
                startTs = m.long("start_ts"),
                endTs = m.long("end_ts"),
                targetS = m.long("target_s"),
                focusS = m.long("focus_s"),
                result = m.str("result", "SELESAI"),
                endReason = m.str("end_reason", "none"),
                awayCount = m.int("away_count"),
                dockLiftCount = m.int("dock_lift_count"),
                userEndTag = m.strOrNull("user_end_tag"),
                isDemo = m.bool("is_demo"),
            )
        }

        /** Seluruh isi sessions/{uid}, diurutkan dari yang paling lama (sama seperti web). */
        fun listFrom(raw: Any?): List<Session> =
            raw.asMap().map { (k, v) -> from(k, v) }.sortedWith(compareBy({ it.startTs }, { it.id }))
    }
}

// ---------- Tanya AI ----------
data class ChatMessage(val id: String, val fromUser: Boolean, val text: String, val provider: String = "", val pending: Boolean = false)

object Chat {
    /** chat/{uid}: tiap catatan berisi pertanyaan + jawaban → jadi 2 gelembung chat. */
    fun historyFrom(raw: Any?, limit: Int = 30): List<ChatMessage> =
        raw.asMap().entries.sortedBy { it.key }.takeLast(limit).flatMap { (k, v) ->
            val m = v.asMap()
            listOf(
                ChatMessage("$k-q", true, m.str("prompt")),
                ChatMessage("$k-a", false, m.str("reply"), provider = m.str("provider")),
            )
        }

    fun request(question: String, nowMs: Long, deviceCode: String?): Map<String, Any> {
        val q = question.trim().take(MAX_QUESTION)
        require(q.isNotEmpty()) { "Pertanyaan masih kosong." }
        return buildMap {
            put("question", q)
            put("ts", nowMs)
            if (!deviceCode.isNullOrBlank()) put("device_code", deviceCode)
        }
    }

    fun providerLabel(provider: String): String = when {
        provider.startsWith("gemini") -> "Gemini"
        provider.startsWith("ollama") -> "Ollama (laptop)"
        provider == "fallback" -> "Ringkasan otomatis"
        provider.isBlank() -> ""
        else -> provider
    }

    const val MAX_QUESTION = 500
    val QUICK_QUESTIONS = listOf(
        "Kenapa kondisiku seperti sekarang?",
        "Hari apa aku sebaiknya belajar, dan berapa menit?",
        "Apakah cahaya meja belajarku sudah cukup?",
        "Ringkas belajarku minggu ini dan beri saran.",
    )
}

// ---------- Hasil perintah (cmd_result/{kode}/{id}) ----------
data class CommandResult(val ok: Boolean, val message: String, val action: String) {
    companion object {
        fun from(raw: Any?): CommandResult? {
            val m = raw.asMap()
            if (m.isEmpty()) return null
            return CommandResult(m.bool("ok"), m.str("message"), m.str("action"))
        }
    }
}
