package id.thematrix.focuslamp.ui

import androidx.compose.foundation.background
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import id.thematrix.focuslamp.core.BridgeStatus
import id.thematrix.focuslamp.core.Device
import id.thematrix.focuslamp.core.Fmt
import id.thematrix.focuslamp.core.Profile
import id.thematrix.focuslamp.core.Validate

@Composable
fun ProfileScreen(
    profile: Profile?,
    devices: List<Device>,
    selectedCode: String?,
    bridge: BridgeStatus,
    nowMs: Long,
    shieldHasAccess: Boolean,
    onSelectDevice: (String) -> Unit,
    onSave: (String, Int) -> Unit,
    onOpenShieldSettings: () -> Unit,
    onScanQr: () -> Unit,
    onSignOut: () -> Unit,
) {
    var name by rememberSaveable(profile?.uid) { mutableStateOf(profile?.fullName ?: "") }
    var goalText by rememberSaveable(profile?.uid) { mutableStateOf((profile?.dailyGoalMin ?: 60).toString()) }
    var error by rememberSaveable { mutableStateOf<String?>(null) }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Profil & Lampu", fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, color = FL.Ink)

        // ---------- Profil ----------
        FlCard {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                val initials = (profile?.fullName ?: "?").split(" ").filter { it.isNotBlank() }.take(2)
                    .joinToString("") { it.first().uppercase() }
                Box(Modifier.size(48.dp).clip(CircleShape).background(FL.Teal), contentAlignment = Alignment.Center) {
                    Text(initials, color = Color.White, fontWeight = FontWeight.Bold)
                }
                Column {
                    Text(profile?.fullName ?: "-", fontWeight = FontWeight.Bold, color = FL.Ink)
                    Text("${profile?.email ?: ""} · @${profile?.username ?: ""}", fontSize = 12.sp, color = FL.Muted)
                }
            }
            Spacer(Modifier.height(12.dp))
            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), label = { Text("Nama lengkap") }, singleLine = true)
            Spacer(Modifier.height(8.dp))
            OutlinedTextField(
                goalText, { goalText = it.filter(Char::isDigit).take(3) }, Modifier.fillMaxWidth(),
                label = { Text("Target belajar harian (menit)") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            )
            if (error != null) Text(error ?: "", color = FL.Danger, fontSize = 13.sp)
            Spacer(Modifier.height(8.dp))
            Button(
                onClick = {
                    val goal = goalText.toIntOrNull() ?: 0
                    error = Validate.goal(goal) ?: if (name.isBlank()) "Nama tidak boleh kosong." else null
                    if (error == null) onSave(name, goal)
                },
                modifier = Modifier.fillMaxWidth(),
            ) { Text("Simpan profil") }
        }

        // ---------- Lampu ----------
        FlCard {
            CardTitle("Lampu FocusLamp")
            Spacer(Modifier.height(6.dp))
            if (devices.isEmpty()) {
                Text("Belum ada lampu. Scan QR di bawah lampu, lalu taruh HP di dock dalam 2 menit.", fontSize = 14.sp, color = FL.Muted)
            }
            devices.forEach { d ->
                Row(
                    Modifier.fillMaxWidth().onTap { onSelectDevice(d.code) }.padding(vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    RadioButton(selected = d.code == selectedCode, onClick = { onSelectDevice(d.code) })
                    Column(Modifier.weight(1f)) {
                        Text(d.name, fontWeight = FontWeight.SemiBold, color = FL.Ink)
                        Text("${d.code} · ${Fmt.STATE_LABEL[d.lastState] ?: d.lastState}", fontSize = 12.sp, color = FL.Muted)
                    }
                }
            }
            Spacer(Modifier.height(8.dp))
            OutlinedButton(onClick = onScanQr, modifier = Modifier.fillMaxWidth()) {
                Text(if (devices.isEmpty()) "Scan QR lampu" else "Pakai lampu lain (scan QR)")
            }
        }

        // ---------- Mode fokus HP ----------
        FlCard {
            CardTitle("Mode fokus HP")
            Spacer(Modifier.height(4.dp))
            Text("Saat sesi berjalan, HP terkunci di FocusLamp dan mode Jangan Ganggu menyala. Semuanya kembali normal " +
                "setelah tombol END di lampu ditekan atau timer habis.", fontSize = 13.sp, color = FL.Muted)
            Spacer(Modifier.height(8.dp))
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Dot(if (shieldHasAccess) FL.Ok else FL.Warn, 10.dp)
                Text(if (shieldHasAccess) "Izin Jangan Ganggu sudah diberikan" else "Izin Jangan Ganggu belum diberikan",
                    fontSize = 14.sp, color = FL.Ink, modifier = Modifier.weight(1f))
            }
            if (!shieldHasAccess) TextButton(onClick = onOpenShieldSettings) { Text("Beri izin sekarang") }
        }

        // ---------- Status sistem ----------
        FlCard {
            CardTitle("Status server")
            Spacer(Modifier.height(6.dp))
            val alive = bridge.isAlive(nowMs)
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Dot(if (alive) FL.Ok else FL.Warn, 10.dp)
                Text(
                    if (alive) "Aktif" + (if (bridge.mqttConnected) " · lampu tersambung" else " · belum tersambung ke lampu")
                    else "Tidak aktif · terakhir aktif ${Fmt.ago(nowMs, bridge.lastSeenMs)}",
                    fontSize = 14.sp, color = FL.Ink,
                )
            }
            Text("Server dijalankan tim FocusLamp. Kalau tidak aktif, hubungi admin.", fontSize = 12.sp, color = FL.Muted)
        }

        OutlinedButton(onClick = onSignOut, modifier = Modifier.fillMaxWidth()) { Text("Keluar", color = FL.Danger) }
        Text("FocusLamp Android · The Matrix Team · SIC Batch 8", fontSize = 11.sp, color = FL.Off,
            modifier = Modifier.align(Alignment.CenterHorizontally))
        Spacer(Modifier.height(8.dp))
    }
}
