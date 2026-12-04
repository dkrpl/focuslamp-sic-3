package id.thematrix.focuslamp.ui

import android.app.Activity
import android.app.ActivityManager
import android.content.Context
import android.content.ContextWrapper
import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import id.thematrix.focuslamp.core.ClaimStatus
import id.thematrix.focuslamp.core.FocusLock
import id.thematrix.focuslamp.core.Fmt
import id.thematrix.focuslamp.core.LiveState
import id.thematrix.focuslamp.core.TimerChoice

/*
 * Alur sesi fokus:
 *   Mulai sesi fokus -> Atur timer (pilihan cepat / bebas) -> Siap (durasi dikirim ke lampu)
 *   -> izin Jangan Ganggu (sekali) -> "Taruh HP di dock, tekan START di lampu"
 *   -> sesi berjalan: HP terkunci di aplikasi + Jangan Ganggu -> END di lampu / timer habis -> normal lagi.
 */

// ---------------- Kunci layar (Sematkan aplikasi, mirip Akses Terpandu di iPhone) ----------------
fun Context.findActivity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivity()
    else -> null
}

/** Nyalakan / matikan "Sematkan aplikasi". Aman dipanggil berulang. */
fun Activity.setAppPinned(on: Boolean) {
    val am = getSystemService(ActivityManager::class.java) ?: return
    val pinned = am.lockTaskModeState != ActivityManager.LOCK_TASK_MODE_NONE
    runCatching {
        if (on && !pinned) startLockTask()
        if (!on && pinned) stopLockTask()
    }
}

// ---------------- Atur timer ----------------
@Composable
fun TimerDialog(busy: Boolean, blocked: String?, onReady: (Int) -> Unit, onDismiss: () -> Unit) {
    var preset by rememberSaveable { mutableStateOf(25) }
    var custom by rememberSaveable { mutableStateOf("") }
    val useCustom = custom.isNotBlank()
    val minutes = if (useCustom) TimerChoice.parse(custom) else preset
    val error = if (useCustom) TimerChoice.error(custom) else null

    AlertDialog(
        onDismissRequest = { if (!busy) onDismiss() },
        title = { Text("Atur timer belajar", fontWeight = FontWeight.ExtraBold) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("Pilih durasi (menit)", fontSize = 13.sp, color = FL.Muted)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    TimerChoice.PRESETS.forEach { d ->
                        FilterChip(
                            selected = !useCustom && preset == d,
                            onClick = { preset = d; custom = "" },
                            label = { Text("$d", Modifier.fillMaxWidth(), textAlign = TextAlign.Center, maxLines = 1) },
                            modifier = Modifier.weight(1f),
                        )
                    }
                }
                OutlinedTextField(
                    value = custom,
                    onValueChange = { custom = it.filter(Char::isDigit).take(3) },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("Atau isi sendiri, mis. 7") },
                    suffix = { Text("menit") },
                    singleLine = true,
                    isError = error != null,
                    supportingText = { Text(error ?: "Bebas ${TimerChoice.MIN}–${TimerChoice.MAX} menit") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                )
                if (blocked != null) Text(blocked, fontSize = 13.sp, color = FL.Danger)
            }
        },
        confirmButton = {
            Button(onClick = { minutes?.let(onReady) }, enabled = minutes != null && !busy && blocked == null) {
                if (busy) CircularProgressIndicator(Modifier.size(18.dp), color = Color.White, strokeWidth = 2.dp)
                else Text(if (minutes != null) "Siap · $minutes menit" else "Siap", fontWeight = FontWeight.Bold)
            }
        },
        dismissButton = { TextButton(onClick = onDismiss, enabled = !busy) { Text("Batal") } },
    )
}

/** Muncul setelah "Siap" bila izin Jangan Ganggu belum diberikan (cukup sekali). */
@Composable
fun ShieldPermissionDialog(onOpen: () -> Unit, onSkip: () -> Unit) {
    AlertDialog(
        onDismissRequest = onSkip,
        title = { Text("Izinkan HP disenyapkan", fontWeight = FontWeight.ExtraBold) },
        text = {
            Text("Saat sesi berjalan, FocusLamp menyalakan mode Jangan Ganggu lalu mematikannya lagi setelah selesai. " +
                "Android meminta izin sekali saja: pilih FocusLamp, lalu aktifkan \"Izinkan Jangan Ganggu\".")
        },
        confirmButton = { Button(onClick = onOpen) { Text("Buka pengaturan") } },
        dismissButton = { TextButton(onClick = onSkip) { Text("Nanti saja") } },
    )
}

// ---------------- Menunggu HP di dock + tombol START ----------------
@Composable
fun ArmedCard(minutes: Int, live: LiveState?, online: Boolean, onChangeTimer: () -> Unit, onCancel: () -> Unit) {
    val docked = live?.dock?.takeIf { online }
    val lampMin = live?.targetS?.let { (it + 30) / 60 }
    FlCard(color = FL.TealSoft) {
        Text("Siap! Tinggal 2 langkah", fontWeight = FontWeight.ExtraBold, fontSize = 18.sp, color = FL.TealDark)
        Spacer(Modifier.height(10.dp))
        StepRow(1, "Taruh HP di dock lampu", done = docked == true)
        Spacer(Modifier.height(6.dp))
        StepRow(2, "Tekan tombol START di lampu", done = false)
        Spacer(Modifier.height(10.dp))
        Text(
            "Timer ${lampMin ?: minutes} menit. Setelah mulai, HP terkunci di FocusLamp dan notifikasi disenyapkan " +
                "sampai kamu menekan tombol END di lampu atau timer habis.",
            fontSize = 13.sp, color = FL.TealDark,
        )
        if (!online) {
            Spacer(Modifier.height(6.dp))
            Text("Lampu belum terhubung. Pastikan lampu menyala.", fontSize = 13.sp, color = FL.Danger)
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = onChangeTimer, modifier = Modifier.weight(1f)) { Text("Ganti timer") }
            TextButton(onClick = onCancel, modifier = Modifier.weight(1f)) { Text("Batal") }
        }
    }
}

@Composable
private fun StepRow(n: Int, text: String, done: Boolean) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Box(
            Modifier.size(26.dp).clip(RoundedCornerShape(50)).background(if (done) FL.Ok else Color.White),
            contentAlignment = Alignment.Center,
        ) {
            if (done) Icon(Icons.Filled.Check, contentDescription = "Sudah", tint = Color.White, modifier = Modifier.size(16.dp))
            else Text("$n", color = FL.TealDark, fontWeight = FontWeight.Bold, fontSize = 13.sp)
        }
        Text(text + if (done) " · sudah" else "", color = FL.Ink, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
    }
}

// ---------------- Layar terkunci selama sesi ----------------
@Composable
fun FocusLockScreen(live: LiveState?, nowMs: Long, onEmergency: () -> Unit) {
    BackHandler(enabled = true) { /* tombol Kembali tidak bisa keluar selama sesi */ }
    val view = LocalView.current
    DisposableEffect(Unit) {
        view.keepScreenOn = true   // HP di dock: layar tetap menyala selama sesi
        onDispose { view.keepScreenOn = false }
    }
    val online = live?.isOnline(nowMs) == true
    val pred = live?.prediction?.takeIf { online }
    val cc = classColor(pred?.label)
    val remaining = live?.displayRemainingS(nowMs)
    val target = live?.targetS
    val fraction = if (remaining != null && target != null && target > 0) remaining.toFloat() / target else 0f

    Column(
        Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color(0xFF14958A), FL.Teal, FL.TealDark)))
            .statusBarsPadding().navigationBarsPadding().padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.SpaceBetween,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text("SESI FOKUS", color = Color.White.copy(alpha = 0.8f), fontSize = 13.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(4.dp))
            Text(if (live?.state == "AWAY") "Timer dijeda, kembali ke meja ya" else "Fokus dulu, HP aman di dock",
                color = Color.White, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold, textAlign = TextAlign.Center)
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            LampRing(
                fraction = fraction,
                ringColor = if (pred != null) cc.dot else Color.White,
                glow = (if (pred != null) cc.dot else Color.White).copy(alpha = 0.18f),
                timer = Fmt.timer(remaining ?: target),
                sub = if (pred != null) cc.title else live?.state?.let { Fmt.STATE_LABEL[it] } ?: "sesi berjalan",
            )
            Spacer(Modifier.height(14.dp))
            Chip("Notifikasi disenyapkan", Color.White.copy(alpha = 0.16f), Color.White)
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                "HP terkunci di FocusLamp sampai sesi selesai.\nTekan tombol END di lampu untuk berhenti.",
                color = Color.White, fontSize = 14.sp, textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(18.dp))
            EmergencyButton(onEmergency)
        }
    }
}

/** Tombol Darurat: harus DITAHAN 3 detik supaya tidak terpencet tanpa sengaja. */
@Composable
private fun EmergencyButton(onEmergency: () -> Unit) {
    var holding by remember { mutableStateOf(false) }
    val progress by animateFloatAsState(
        targetValue = if (holding) 1f else 0f,
        animationSpec = tween(if (holding) FocusLock.EMERGENCY_HOLD_MS.toInt() else 200, easing = LinearEasing),
        finishedListener = { if (it >= 1f && holding) { holding = false; onEmergency() } },
        label = "darurat",
    )
    Box(
        Modifier.fillMaxWidth().height(48.dp).clip(RoundedCornerShape(50))
            .background(Color.White.copy(alpha = 0.14f))
            .pointerInput(Unit) {
                detectTapGestures(onPress = {
                    holding = true
                    tryAwaitRelease()
                    holding = false
                })
            },
        contentAlignment = Alignment.CenterStart,
    ) {
        Box(Modifier.fillMaxWidth(progress).height(48.dp).background(Color(0xFFE5484D).copy(alpha = 0.85f)))
        Text(
            if (holding) "Tahan terus… ${((1f - progress) * 3).toInt() + 1}" else "Darurat · tahan 3 detik untuk membuka",
            color = Color.White, fontWeight = FontWeight.Bold, fontSize = 14.sp,
            modifier = Modifier.fillMaxWidth(), textAlign = TextAlign.Center,
        )
    }
}

// ---------------- Scan QR lampu ----------------
@Composable
fun PairDialog(status: ClaimStatus, nowMs: Long, onScanAgain: () -> Unit, onClose: () -> Unit) {
    val title = when {
        status.done -> "Lampu tertaut"
        status.failed -> "Belum berhasil"
        status.waiting -> "Taruh HP di dock"
        else -> "Menghubungkan lampu"
    }
    AlertDialog(
        onDismissRequest = { if (!status.waiting && status.status != "sending") onClose() },
        title = { Text(title, fontWeight = FontWeight.ExtraBold) },
        text = {
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
                Text(status.message, textAlign = TextAlign.Center)
                if (status.waiting) {
                    val left = status.secondsLeft(nowMs)
                    Spacer(Modifier.height(14.dp))
                    Text("%d:%02d".format(left / 60, left % 60), fontSize = 34.sp, fontWeight = FontWeight.ExtraBold, color = FL.Teal)
                    Text("sisa waktu", fontSize = 12.sp, color = FL.Muted)
                    Spacer(Modifier.height(6.dp))
                    Text("Ini memastikan kamu benar-benar ada di dekat lampu.", fontSize = 12.sp, color = FL.Muted, textAlign = TextAlign.Center)
                } else if (status.status == "sending") {
                    Spacer(Modifier.height(12.dp))
                    CircularProgressIndicator(Modifier.size(28.dp))
                }
            }
        },
        confirmButton = {
            when {
                status.failed -> Button(onClick = onScanAgain) { Text("Scan lagi") }
                status.done -> Button(onClick = onClose) { Text("Oke") }
                else -> {}
            }
        },
        dismissButton = {
            if (!status.done) TextButton(onClick = onClose) { Text(if (status.failed) "Tutup" else "Batal") }
        },
    )
}
