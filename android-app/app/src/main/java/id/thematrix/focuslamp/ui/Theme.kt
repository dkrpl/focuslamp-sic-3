package id.thematrix.focuslamp.ui

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

/** Warna sama dengan dashboard web (web-streamlit/ui.py). */
object FL {
    val Teal = Color(0xFF0F766E)
    val TealDark = Color(0xFF0B4F4A)
    val TealSoft = Color(0xFFE6F6F2)
    val Bg = Color(0xFFF3F8F6)
    val Ink = Color(0xFF0F172A)
    val Muted = Color(0xFF4B5563)
    val Line = Color(0xFFE2ECE8)
    val Ok = Color(0xFF10B981)
    val Warn = Color(0xFFF59E0B)
    val Off = Color(0xFF9CA3AF)
    val Danger = Color(0xFFB42318)
}

/** Warna tiap kelas prediksi ML (sama dengan CLASS_META di web). */
data class ClassColor(val title: String, val bg: Color, val fg: Color, val dot: Color)

fun classColor(label: String?): ClassColor = when (label) {
    "OPTIMAL_FOCUS" -> ClassColor("Fokus Optimal", Color(0xFFE3F6EC), Color(0xFF1E7A4C), Color(0xFF34D399))
    "LOW_LIGHT_RISK" -> ClassColor("Cahaya Kurang", Color(0xFFFFF4DB), Color(0xFF8A5A00), Color(0xFFFBBF24))
    "DISTRACTED" -> ClassColor("Terganggu", Color(0xFFFDE8E8), Color(0xFFB42318), Color(0xFFFB923C))
    "AWAY" -> ClassColor("Meninggalkan Meja", Color(0xFFF3E5F5), Color(0xFF7B1FA2), Color(0xFFC084FC))
    else -> ClassColor("Belum ada prediksi", Color(0xFFEEF2F1), FL.Muted, FL.Off)
}

@Composable
fun FocusLampTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = FL.Teal,
            onPrimary = Color.White,
            primaryContainer = FL.TealSoft,
            onPrimaryContainer = FL.TealDark,
            secondary = FL.TealDark,
            // Tanpa ini Material 3 memakai warna bawaan UNGU untuk bar navigasi, chip terpilih & dialog
            secondaryContainer = FL.TealSoft,
            onSecondaryContainer = FL.TealDark,
            tertiary = FL.TealDark,
            background = FL.Bg,
            onBackground = FL.Ink,
            surface = Color.White,
            onSurface = FL.Ink,
            surfaceVariant = FL.TealSoft,
            onSurfaceVariant = FL.Muted,
            surfaceTint = FL.Teal,
            surfaceContainerLowest = Color.White,
            surfaceContainerLow = Color.White,
            surfaceContainer = Color.White,
            surfaceContainerHigh = Color.White,
            surfaceContainerHighest = FL.TealSoft,
            // Garis kotak isian (email/password) harus cukup terlihat
            outline = Color(0xFF9DB5AE),
            outlineVariant = FL.Line,
            error = FL.Danger,
        ),
        shapes = Shapes(
            small = RoundedCornerShape(12.dp),
            medium = RoundedCornerShape(16.dp),
            large = RoundedCornerShape(22.dp),
        ),
        content = content,
    )
}
