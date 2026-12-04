package id.thematrix.focuslamp

import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import id.thematrix.focuslamp.data.PushTokens

/**
 * Menerima sinyal dari dashboard saat sesi fokus mulai/selesai, walau aplikasi sudah ditutup.
 * Pesannya berupa data (tanpa notifikasi terlihat): {"type":"focus_shield","in_session":"1"|"0","device":"fl-01"}.
 */
class FocusLampMessagingService : FirebaseMessagingService() {
    override fun onMessageReceived(message: RemoteMessage) {
        val data = message.data
        if (data["type"] != "focus_shield") return
        FocusShield(this).update(inSession = data["in_session"] == "1")
    }

    /** Token HP berganti (pasang ulang aplikasi, hapus data, dll.): simpan yang baru untuk akun yang login. */
    override fun onNewToken(token: String) {
        PushTokens.save(token)
    }
}
