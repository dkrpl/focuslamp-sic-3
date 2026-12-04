package id.thematrix.focuslamp.data

import com.google.firebase.FirebaseNetworkException
import com.google.firebase.FirebaseTooManyRequestsException
import com.google.firebase.auth.FirebaseAuthInvalidCredentialsException
import com.google.firebase.auth.FirebaseAuthInvalidUserException
import com.google.firebase.auth.FirebaseAuthUserCollisionException
import com.google.firebase.auth.FirebaseAuthWeakPasswordException
import com.google.firebase.database.DatabaseException

/** Ubah error teknis Firebase menjadi kalimat yang dipahami pengguna. */
fun friendly(e: Throwable): String = when (e) {
    is UsernameTakenException -> e.message ?: "Username sudah dipakai."
    is LoginNotFoundException -> "Email/username atau password salah."
    is FirebaseAuthWeakPasswordException -> "Password terlalu lemah. Gunakan minimal 6 karakter."
    is FirebaseAuthUserCollisionException -> "Email ini sudah terdaftar. Silakan masuk."
    is FirebaseAuthInvalidUserException ->
        if (e.errorCode == "ERROR_USER_DISABLED") "Akun ini dinonaktifkan oleh administrator."
        else "Email/username atau password salah."
    is FirebaseAuthInvalidCredentialsException -> "Email/username atau password salah."
    is FirebaseNetworkException -> "Tidak ada koneksi internet. Periksa jaringan lalu coba lagi."
    is FirebaseTooManyRequestsException -> "Terlalu banyak percobaan. Tunggu beberapa menit."
    is DatabaseException ->
        if (e.message.orEmpty().contains("Permission denied", true)) "Akses ditolak oleh aturan keamanan Firebase."
        else "Database bermasalah: ${e.message}"
    else -> e.message?.takeIf { it.isNotBlank() } ?: "Terjadi kesalahan. Coba lagi."
}
