package id.thematrix.focuslamp

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import android.content.Context
import id.thematrix.focuslamp.core.Advice
import id.thematrix.focuslamp.core.BridgeStatus
import id.thematrix.focuslamp.core.ClaimStatus
import id.thematrix.focuslamp.core.LoginId
import id.thematrix.focuslamp.core.FocusLock
import id.thematrix.focuslamp.core.Notice
import id.thematrix.focuslamp.core.Pairing
import id.thematrix.focuslamp.core.Schedule
import id.thematrix.focuslamp.core.Chat
import id.thematrix.focuslamp.core.ChatMessage
import id.thematrix.focuslamp.core.CommandResult
import id.thematrix.focuslamp.core.Commands
import id.thematrix.focuslamp.core.Device
import id.thematrix.focuslamp.core.Gamification
import id.thematrix.focuslamp.core.LiveState
import id.thematrix.focuslamp.core.Profile
import id.thematrix.focuslamp.core.Session
import id.thematrix.focuslamp.core.Stats
import id.thematrix.focuslamp.core.WIB
import id.thematrix.focuslamp.core.WeeklyStats
import id.thematrix.focuslamp.core.asMap
import id.thematrix.focuslamp.data.PushTokens
import id.thematrix.focuslamp.data.Repo
import id.thematrix.focuslamp.data.friendly
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import java.time.LocalDate

/** Status layar masuk/daftar. */
data class AuthUi(val busy: Boolean = false, val error: String? = null, val info: String? = null)

@OptIn(ExperimentalCoroutinesApi::class)
class MainViewModel(app: Application) : AndroidViewModel(app) {
    private val repo = Repo()
    val shield = FocusShield(app)

    private fun <T> Flow<T>.keep(initial: T): StateFlow<T> =
        stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), initial)

    // Jam internal tiap detik: untuk hitung mundur timer & cek data basi
    val nowMs: StateFlow<Long> = flow {
        while (true) {
            emit(System.currentTimeMillis()); delay(1_000)
        }
    }.keep(System.currentTimeMillis())

    // ---------------- Akun ----------------
    val uid: StateFlow<String?> = repo.authState().keep(repo.currentUid)
    val authUi = MutableStateFlow(AuthUi())

    /** null = sedang memuat; Profile = siap. Akun tanpa profil dibuatkan otomatis oleh server saat login web. */
    val profile: StateFlow<Profile?> = uid.flatMapLatest { u ->
        if (u == null) flowOf(null) else repo.observe("users/$u").map { Profile.from(u, it) }.safe(null)
    }.keep(null)

    fun signIn(identifier: String, password: String) = authAction { repo.signIn(identifier, password) }

    fun register(email: String, username: String, fullName: String, password: String) =
        authAction { repo.register(email, username, fullName, password) }

    fun resetPassword(email: String) = viewModelScope.launch {
        authUi.value = AuthUi(busy = true)
        authUi.value = try {
            val to = repo.sendPasswordReset(email)
            AuthUi(info = "Link ganti password dikirim ke ${LoginId.mask(to)}. Cek kotak masuk / spam.")
        } catch (e: Exception) {
            AuthUi(error = friendly(e))
        }
    }

    private fun authAction(block: suspend () -> Unit) = viewModelScope.launch {
        authUi.value = AuthUi(busy = true)
        authUi.value = try {
            block(); AuthUi()
        } catch (e: Exception) {
            AuthUi(error = friendly(e))
        }
    }

    fun signOut() = viewModelScope.launch {
        shield.update(false)
        withTimeoutOrNull(5_000) { PushTokens.remove() }  // hapus token dulu selagi masih login
        repo.signOut()
    }

    // ---------------- Pesan singkat (snackbar) ----------------
    val toast = MutableStateFlow<String?>(null)
    fun clearToast() { toast.value = null }

    // ---------------- Lampu ----------------
    private val deviceCodes: StateFlow<List<String>> = uid.flatMapLatest { u ->
        if (u == null) flowOf(emptyList()) else repo.observe("user_devices/$u").map { raw -> raw.asMap().keys.sorted() }.safe(emptyList())
    }.keep(emptyList())

    val devices: StateFlow<List<Device>> = deviceCodes.flatMapLatest { codes ->
        if (codes.isEmpty()) flowOf(emptyList())
        else combine(codes.map { c -> repo.observe("devices/$c").map { Device.from(c, it) }.safe(Device.from(c, null)) }) { it.toList() }
    }.keep(emptyList())

    private val chosenCode = MutableStateFlow<String?>(null)
    val selectedCode: StateFlow<String?> = combine(deviceCodes, chosenCode) { codes, chosen ->
        chosen?.takeIf { it in codes } ?: codes.firstOrNull()
    }.keep(null)

    fun selectDevice(code: String) { chosenCode.value = code }

    val live: StateFlow<LiveState?> = selectedCode.flatMapLatest { code ->
        if (code == null) flowOf(null) else repo.observe("live/$code").map { LiveState.from(code, it) }.safe(null)
    }.keep(null)

    val bridge: StateFlow<BridgeStatus> = uid.flatMapLatest { u ->
        if (u == null) flowOf(BridgeStatus.NONE) else repo.observe("bridge/status").map { BridgeStatus.from(it) }.safe(BridgeStatus.NONE)
    }.keep(BridgeStatus.NONE)

    val commandBusy = MutableStateFlow(false)

    /** Kirim perintah ke lampu lalu tunggu jawabannya. null = tidak ada jawaban / diblok (pesan sudah di toast). */
    private suspend fun sendAndWait(build: (String, Long) -> Map<String, Any>): CommandResult? {
        val u = uid.value ?: return null
        val code = selectedCode.value
        val now = System.currentTimeMillis()
        Commands.blockedReason(bridge.value, now, code != null)?.let { toast.value = it; return null }
        return try {
            val id = repo.sendCommand(code!!, build(u, now))
            withTimeoutOrNull(15_000) {
                repo.observe("cmd_result/$code/$id").map { CommandResult.from(it) }.filterNotNull().first()
            } ?: run { toast.value = "Server belum menjawab. Coba lagi sebentar lagi."; null }
        } catch (e: Exception) {
            toast.value = friendly(e); null
        }
    }

    // ---------------- Alur sesi fokus (start & stop lewat tombol di lampu) ----------------
    /** Durasi yang sudah dikirim ke lampu; aplikasi menunggu HP ditaruh di dock + tombol START ditekan. */
    val armedMinutes = MutableStateFlow<Int?>(null)

    /** Langkah "Siap": kirim durasi ke lampu. onDone(true) bila berhasil. */
    fun arm(minutes: Int, onDone: (Boolean) -> Unit) = viewModelScope.launch {
        commandBusy.value = true
        val res = try {
            sendAndWait { u, now -> Commands.setDuration(u, now, minutes) }
        } finally {
            commandBusy.value = false
        }
        val ok = res?.ok == true
        if (ok) {
            armedMinutes.value = minutes
        } else if (res != null) {
            toast.value = res.message
        }
        onDone(ok)
    }

    fun cancelArm() { armedMinutes.value = null }

    /** Tombol Darurat sudah melepas kunci; true sampai sesi itu benar-benar berakhir. */
    private val lockSuppressed = MutableStateFlow(false)

    /** HP dikunci di aplikasi (Sematkan aplikasi) selama sesi berjalan; lepas otomatis saat waktu habis. */
    val lockActive: StateFlow<Boolean> = combine(live, nowMs, lockSuppressed) { l, now, sup ->
        FocusLock.shouldLock(l, now, sup)
    }.distinctUntilChanged().keep(false)

    /** Tombol Darurat (ditahan 3 detik): buka kunci, matikan Jangan Ganggu, dan hentikan sesi di lampu. */
    fun emergencyUnlock() {
        lockSuppressed.value = true
        armedMinutes.value = null
        shield.update(false)
        toast.value = "Kunci dibuka (darurat). Sesi dihentikan."
        viewModelScope.launch { sendAndWait { u, now -> Commands.stop(u, now) } }
    }

    // ---------------- Tautkan lampu lewat scan QR ----------------
    val pairStatus = MutableStateFlow<ClaimStatus?>(null)

    fun pair(raw: String?) = viewModelScope.launch {
        val u = uid.value ?: return@launch
        val code = Pairing.parse(raw)
        if (code == null) {
            toast.value = "QR ini bukan QR lampu FocusLamp. Scan QR di bawah lampu."; return@launch
        }
        if (!bridge.value.isAlive(System.currentTimeMillis())) {
            toast.value = "Server FocusLamp sedang tidak aktif. Coba lagi sebentar lagi."; return@launch
        }
        pairStatus.value = ClaimStatus("sending", "Mengecek QR…", 0L, code.deviceCode)
        try {
            val id = repo.sendClaim(u, Pairing.request(code, System.currentTimeMillis()))
            val final = withTimeoutOrNull((Pairing.WAIT_SEC + 30) * 1000L) {
                repo.observe("claim_res/$u/$id").map { ClaimStatus.from(it) }.filterNotNull()
                    .onEach { pairStatus.value = it }.first { !it.waiting }
            }
            if (final == null) {
                pairStatus.value = ClaimStatus("error", "Server tidak menjawab. Scan QR lagi.", 0L, code.deviceCode)
            } else if (final.done) {
                chosenCode.value = final.deviceCode
            }
        } catch (e: Exception) {
            pairStatus.value = ClaimStatus("error", friendly(e), 0L, code.deviceCode)
        }
    }

    fun closePair() { pairStatus.value = null }

    // ---------------- Riwayat & statistik (rumus sama dengan web) ----------------
    val sessions: StateFlow<List<Session>> = uid.flatMapLatest { u ->
        if (u == null) flowOf(emptyList()) else repo.observe("sessions/$u").map { Session.listFrom(it) }.safe(emptyList())
    }.keep(emptyList())

    private val today: Flow<LocalDate> = nowMs.map { LocalDate.now(WIB) }.distinctUntilChanged() // berganti saat tengah malam

    val weekly: StateFlow<WeeklyStats?> = combine(sessions, profile, today) { s, p, d ->
        Stats.weekly(s, p?.dailyGoalMin ?: 60, d)
    }.keep(null)

    val gamification: StateFlow<Gamification?> = combine(sessions, today) { s, d -> Stats.gamification(s, d) }.keep(null)

    fun tagSession(sessionId: String, tag: String) = viewModelScope.launch {
        val u = uid.value ?: return@launch
        try {
            repo.setSessionTag(u, sessionId, tag); toast.value = "Catatan sesi tersimpan."
        } catch (e: Exception) {
            toast.value = friendly(e)
        }
    }

    fun saveProfile(fullName: String, goal: Int) = viewModelScope.launch {
        val u = uid.value ?: return@launch
        try {
            repo.updateProfile(u, fullName, goal); toast.value = "Profil disimpan."
        } catch (e: Exception) {
            toast.value = friendly(e)
        }
    }

    // ---------------- Tanya AI (dijawab jembatan dengan AI yang sama dengan web) ----------------
    private val history: StateFlow<List<ChatMessage>> = uid.flatMapLatest { u ->
        if (u == null) flowOf(emptyList()) else repo.observeLast("chat/$u", 30).map { Chat.historyFrom(it) }.safe(emptyList())
    }.keep(emptyList())

    private val pending = MutableStateFlow<List<ChatMessage>>(emptyList())
    val chatMessages: StateFlow<List<ChatMessage>> = combine(history, pending) { h, p -> h + p }.keep(emptyList())
    val chatBusy = MutableStateFlow(false)

    // ---------------- Saran untukmu (dari riwayat sendiri) ----------------
    val schedule: StateFlow<Schedule?> = combine(sessions, today) { s, d -> Advice.schedule(s, d) }.keep(null)
    val tip: StateFlow<String?> = sessions.map { Advice.tip(it) }.keep(null)

    fun ask(question: String) = viewModelScope.launch {
        val u = uid.value ?: return@launch
        val q = question.trim()
        if (q.isEmpty() || chatBusy.value) return@launch
        if (!bridge.value.isAlive(System.currentTimeMillis())) {
            toast.value = "Server FocusLamp sedang tidak aktif, jadi AI belum bisa menjawab. Coba lagi sebentar lagi."
            return@launch
        }
        chatBusy.value = true
        val tempId = "tmp-${System.currentTimeMillis()}"
        pending.value = listOf(ChatMessage("$tempId-q", true, q), ChatMessage("$tempId-a", false, "Sedang berpikir…", pending = true))
        try {
            val id = repo.askAi(u, Chat.request(q, System.currentTimeMillis(), selectedCode.value))
            val res = withTimeoutOrNull(100_000) { repo.observe("chat_res/$u/$id").filterNotNull().first() }.asMap()
            pending.value = when {
                res.isEmpty() -> listOf(ChatMessage("$tempId-q", true, q), ChatMessage("$tempId-a", false, "AI belum menjawab. Coba lagi sebentar lagi."))
                res["ok"] == true -> emptyList() // jawaban sudah masuk ke riwayat chat/{uid}
                else -> listOf(ChatMessage("$tempId-q", true, q), ChatMessage("$tempId-a", false, res["reply"]?.toString() ?: "Gagal."))
            }
        } catch (e: Exception) {
            pending.value = emptyList()
            toast.value = friendly(e)
        } finally {
            chatBusy.value = false
        }
    }

    // ---------------- Focus Shield (Jangan Ganggu otomatis) ----------------
    val shieldOn = MutableStateFlow(shield.enabled)
    /** Izin Jangan Ganggu bisa berubah di Pengaturan; dicek ulang setiap aplikasi kembali dibuka. */
    val shieldAccess = MutableStateFlow(shield.hasAccess)

    private fun liveInSession(): Boolean =
        !lockSuppressed.value && (live.value?.let { it.inSession && it.isOnline(System.currentTimeMillis()) } ?: false)

    fun setShield(on: Boolean) {
        shield.enabled = on; shieldOn.value = on
        if (on) shield.update(liveInSession())
    }

    fun refreshShieldAccess() {
        shieldAccess.value = shield.hasAccess
        shield.update(liveInSession())
    }

    init {
        var wasInSession = false
        viewModelScope.launch {
            live.collect { l ->
                val inSession = l?.inSession == true
                if (inSession) armedMinutes.value = null          // sesi sudah dimulai dari tombol lampu
                if (!inSession) lockSuppressed.value = false      // sesi selesai: siap dikunci lagi di sesi berikutnya
                if (wasInSession && !inSession && l != null) toast.value = "Sesi selesai. HP kembali normal."
                wasInSession = inSession
                shield.update(liveInSession())
            }
        }
        // Pemberitahuan: lampu dipakai orang lain (scan QR di HP lain)
        val seen = getApplication<Application>().getSharedPreferences("notices", Context.MODE_PRIVATE)
        viewModelScope.launch {
            uid.filterNotNull().distinctUntilChanged().flatMapLatest { u ->
                repo.observeLast("notices/$u", 5).map { Notice.latest(it) }.safe(null)
            }.filterNotNull().collect { n ->
                val fresh = System.currentTimeMillis() - n.ts < 7L * 24 * 3600 * 1000
                if (n.id != seen.getString("last", null)) {
                    seen.edit().putString("last", n.id).apply()
                    if (fresh) toast.value = n.message
                }
            }
        }
        // Setiap login: daftarkan token HP supaya dashboard bisa menyalakan Focus Shield walau aplikasi ditutup
        viewModelScope.launch {
            uid.filterNotNull().distinctUntilChanged().collect { PushTokens.save() }
        }
    }

    /** Listener Firebase yang ditolak (mis. aturan) tidak boleh membuat aplikasi crash. */
    private fun <T> Flow<T>.safe(fallback: T): Flow<T> = catch { e ->
        toast.value = friendly(e); emit(fallback)
    }
}
