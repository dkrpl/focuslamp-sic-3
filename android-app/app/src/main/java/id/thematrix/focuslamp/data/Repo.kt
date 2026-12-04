package id.thematrix.focuslamp.data

import id.thematrix.focuslamp.core.LoginId
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.database.DataSnapshot
import com.google.firebase.database.DatabaseError
import com.google.firebase.database.FirebaseDatabase
import com.google.firebase.database.Query
import com.google.firebase.database.ValueEventListener
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.tasks.await
import java.time.ZoneOffset
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter

/**
 * Semua akses Firebase ada di sini. Struktur data mengikuti "kontrak data" di
 * firebase/PANDUAN_FIREBASE.md, dan aturan keamanannya di firebase/database.rules.json.
 * Aplikasi TIDAK menyimpan kunci MQTT / kunci AI apa pun.
 */
class Repo {
    private val auth: FirebaseAuth = FirebaseAuth.getInstance()
    private val db: FirebaseDatabase = FirebaseDatabase.getInstance()

    val currentUid: String? get() = auth.currentUser?.uid

    // ---------------- Akun ----------------
    fun authState(): Flow<String?> = callbackFlow {
        val listener = FirebaseAuth.AuthStateListener { trySend(it.currentUser?.uid) }
        auth.addAuthStateListener(listener)
        awaitClose { auth.removeAuthStateListener(listener) }
    }

    /** Masuk dengan email atau username. */
    suspend fun signIn(identifier: String, password: String) {
        val email = resolveEmail(identifier) ?: throw LoginNotFoundException()
        auth.signInWithEmailAndPassword(email, password).await()
    }

    /** Email -> dipakai apa adanya. Username -> cari emailnya di login_names (boleh dibaca sebelum login). */
    suspend fun resolveEmail(identifier: String): String? {
        val id = LoginId.normalize(identifier)
        if (LoginId.isEmail(id)) return id
        val key = LoginId.key(id) ?: return null
        return db.getReference("login_names/$key").get().await().getValue(String::class.java)
    }

    /** Daftar akun baru: akun Firebase Auth + profil + username unik (satu tulisan atomik). */
    suspend fun register(email: String, username: String, fullName: String, password: String) {
        val cleanEmail = email.trim().lowercase()
        val cleanUser = username.trim().lowercase()
        val result = auth.createUserWithEmailAndPassword(cleanEmail, password).await()
        val user = result.user ?: throw IllegalStateException("Akun gagal dibuat.")
        val profile = mapOf(
            "email" to cleanEmail,
            "username" to cleanUser,
            "full_name" to fullName.trim().ifBlank { cleanUser },
            "role" to "user",
            "is_active" to true,
            "daily_goal_min" to 60,
            "created_at" to nowUtcString(),
        )
        try {
            db.reference.updateChildren(mapOf(
                "users/${user.uid}" to profile,
                "usernames/$cleanUser" to user.uid,
                "login_names/$cleanUser" to cleanEmail,   // supaya bisa masuk pakai username
            )).await()
        } catch (e: Exception) {
            // Username sudah dipakai orang lain → batalkan akun supaya bisa daftar ulang dengan username lain
            runCatching { user.delete().await() }
            throw UsernameTakenException()
        }
    }

    /** Kirim link ganti password. Boleh diisi email atau username; mengembalikan email tujuan. */
    suspend fun sendPasswordReset(identifier: String): String {
        val email = resolveEmail(identifier) ?: throw LoginNotFoundException()
        auth.sendPasswordResetEmail(email).await()
        return email
    }

    fun signOut() = auth.signOut()

    suspend fun updateProfile(uid: String, fullName: String, dailyGoalMin: Int) {
        db.getReference("users/$uid").updateChildren(mapOf("full_name" to fullName.trim(), "daily_goal_min" to dailyGoalMin)).await()
    }

    // ---------------- Membaca data realtime ----------------
    /** Dengarkan satu lokasi; setiap perubahan di Firebase langsung dikirim sebagai nilai baru. */
    fun observe(path: String): Flow<Any?> = observeQuery(db.getReference(path))

    /** Hanya N data terakhir (hemat kuota unduhan), mis. riwayat chat. */
    fun observeLast(path: String, n: Int): Flow<Any?> = observeQuery(db.getReference(path).orderByKey().limitToLast(n))

    private fun observeQuery(query: Query): Flow<Any?> = callbackFlow {
        val listener = object : ValueEventListener {
            override fun onDataChange(snapshot: DataSnapshot) {
                trySend(snapshot.value)
            }

            override fun onCancelled(error: DatabaseError) {
                close(error.toException())
            }
        }
        query.addValueEventListener(listener)
        awaitClose { query.removeEventListener(listener) }
    }

    // ---------------- Menulis ----------------
    /** Kirim perintah ke lampu lewat jembatan. Mengembalikan id untuk menunggu cmd_result. */
    suspend fun sendCommand(deviceCode: String, payload: Map<String, Any>): String {
        val ref = db.getReference("cmd/$deviceCode").push()
        ref.setValue(payload).await()
        return ref.key ?: throw IllegalStateException("Perintah gagal dibuat.")
    }

    /** Kirim pertanyaan Tanya AI. Mengembalikan id untuk menunggu chat_res. */
    suspend fun askAi(uid: String, payload: Map<String, Any>): String {
        val ref = db.getReference("chat_req/$uid").push()
        ref.setValue(payload).await()
        return ref.key ?: throw IllegalStateException("Pertanyaan gagal dikirim.")
    }

    /** Kirim hasil scan QR lampu. Mengembalikan id untuk menunggu claim_res (status: taruh HP di dock). */
    suspend fun sendClaim(uid: String, payload: Map<String, Any>): String {
        val ref = db.getReference("claim_req/$uid").push()
        ref.setValue(payload).await()
        return ref.key ?: throw IllegalStateException("Permintaan gagal dikirim.")
    }

    suspend fun setSessionTag(uid: String, sessionId: String, tag: String) {
        db.getReference("sessions/$uid/$sessionId/user_end_tag").setValue(tag).await()
    }

    private fun nowUtcString(): String =
        ZonedDateTime.now(ZoneOffset.UTC).format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss"))
}

class UsernameTakenException : Exception("Username sudah dipakai. Coba username lain.")
class LoginNotFoundException : Exception("Email/username atau password salah.")
