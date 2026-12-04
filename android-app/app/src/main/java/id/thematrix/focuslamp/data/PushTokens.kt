package id.thematrix.focuslamp.data

import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.database.FirebaseDatabase
import com.google.firebase.database.ServerValue
import com.google.firebase.messaging.FirebaseMessaging
import kotlinx.coroutines.tasks.await

/**
 * Token push HP disimpan di push_tokens/{uid}/{token} supaya dashboard bisa membangunkan aplikasi
 * untuk Focus Shield. Token bukan rahasia (tidak bisa dipakai untuk masuk akun) dan hanya bisa dibaca
 * pemiliknya serta server (lihat firebase/database.rules.json).
 */
object PushTokens {
    private fun ref(uid: String, token: String) = FirebaseDatabase.getInstance().getReference("push_tokens/$uid/$token")

    /** Dipanggil setelah login dan saat token berganti. Diam saja bila gagal (Focus Shield tetap jalan saat aplikasi terbuka). */
    fun save(token: String? = null) {
        val uid = FirebaseAuth.getInstance().currentUser?.uid ?: return
        if (token != null) {
            write(uid, token)
        } else {
            FirebaseMessaging.getInstance().token.addOnSuccessListener { write(uid, it) }
        }
    }

    private fun write(uid: String, token: String) {
        if (!Regex("^[A-Za-z0-9:_-]{20,700}$").matches(token)) return
        ref(uid, token).setValue(mapOf("platform" to "android", "updated_at" to ServerValue.TIMESTAMP))
    }

    /** Saat keluar akun: hapus token supaya HP ini tidak lagi disenyapkan oleh lampu akun tersebut. */
    suspend fun remove() {
        val uid = FirebaseAuth.getInstance().currentUser?.uid ?: return
        runCatching {
            val token = FirebaseMessaging.getInstance().token.await()
            ref(uid, token).removeValue().await()
        }
    }
}
