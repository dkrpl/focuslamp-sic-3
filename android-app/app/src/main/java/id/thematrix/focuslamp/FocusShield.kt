package id.thematrix.focuslamp

import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.provider.Settings

/**
 * Focus Shield: saat sesi fokus di lampu berjalan, HP otomatis masuk mode Jangan Ganggu (prioritas),
 * lalu kembali normal setelah sesi selesai. Hanya mengembalikan mode yang ia nyalakan sendiri.
 * Butuh izin "Akses Jangan Ganggu" yang diberikan pengguna di Pengaturan Android (sekali saja).
 *
 * Menyala BAWAAN (tujuan utama aplikasi). Dipicu dari dua jalur:
 *  1. aplikasi terbuka / di latar: mendengar live/{kode} di Firebase,
 *  2. aplikasi sudah ditutup: push dari dashboard (FocusLampMessagingService).
 */
class FocusShield(context: Context) {
    private val app = context.applicationContext
    private val nm = app.getSystemService(NotificationManager::class.java)
    private val prefs = app.getSharedPreferences("focus_shield", Context.MODE_PRIVATE)

    var enabled: Boolean
        get() = prefs.getBoolean("enabled", true)
        set(value) {
            prefs.edit().putBoolean("enabled", value).apply()
            if (!value) release()
        }

    val hasAccess: Boolean get() = nm?.isNotificationPolicyAccessGranted == true

    /** true bila mode Jangan Ganggu sedang dinyalakan oleh Focus Shield. */
    val active: Boolean get() = prefs.getBoolean("we_enabled", false)

    /** Tawaran izin saat pertama kali login hanya muncul sekali. */
    var introShown: Boolean
        get() = prefs.getBoolean("intro_shown", false)
        set(value) = prefs.edit().putBoolean("intro_shown", value).apply()

    fun accessSettingsIntent(): Intent =
        Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

    /** Panggil setiap ada data live baru. */
    fun update(inSession: Boolean) {
        if (!enabled || !hasAccess) return
        if (inSession) engage() else release()
    }

    private fun engage() {
        val manager = nm ?: return
        if (active) return
        if (manager.currentInterruptionFilter == NotificationManager.INTERRUPTION_FILTER_ALL) {
            runCatching { manager.setInterruptionFilter(NotificationManager.INTERRUPTION_FILTER_PRIORITY) }
                .onSuccess { prefs.edit().putBoolean("we_enabled", true).apply() }
        }
    }

    private fun release() {
        val manager = nm ?: return
        if (!active) return
        if (hasAccess) runCatching { manager.setInterruptionFilter(NotificationManager.INTERRUPTION_FILTER_ALL) }
        prefs.edit().putBoolean("we_enabled", false).apply()
    }
}
