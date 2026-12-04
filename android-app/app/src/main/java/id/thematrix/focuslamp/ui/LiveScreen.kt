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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import id.thematrix.focuslamp.core.BridgeStatus
import id.thematrix.focuslamp.core.Commands
import id.thematrix.focuslamp.core.Device
import id.thematrix.focuslamp.core.Fmt
import id.thematrix.focuslamp.core.LiveState

@Composable
fun LiveScreen(
    device: Device?,
    live: LiveState?,
    bridge: BridgeStatus,
    nowMs: Long,
    busy: Boolean,
    armedMinutes: Int?,
    onOpenTimer: () -> Unit,
    onCancelArm: () -> Unit,
    onScanQr: () -> Unit,
) {
    val online = live?.isOnline(nowMs) == true
    val pred = live?.prediction?.takeIf { online }
    val cc = classColor(pred?.label)
    val blocked = Commands.blockedReason(bridge, nowMs, device != null)

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Column {
                Text("Live Monitoring", fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, color = FL.Ink)
                Text(device?.let { "${it.name} · ${it.code}" } ?: "Belum ada lampu", fontSize = 13.sp, color = FL.Muted)
            }
            OnlineChip(online)
        }
        BridgeBanner(bridge, nowMs)

        // ---------- Belum ada lampu: scan QR ----------
        if (device == null) {
            FlCard(color = FL.TealSoft) {
                CardTitle("Hubungkan lampu", FL.TealDark)
                Spacer(Modifier.height(6.dp))
                Text("Scan QR di bawah lampu FocusLamp, lalu taruh HP di dock dalam 2 menit.", fontSize = 14.sp, color = FL.TealDark)
                Spacer(Modifier.height(10.dp))
                Button(onClick = onScanQr, modifier = Modifier.fillMaxWidth().height(48.dp)) { Text("Scan QR lampu", fontWeight = FontWeight.Bold) }
            }
        }

        // ---------- Sesi fokus ----------
        when {
            live?.inSession == true -> FlCard {
                CardTitle("Sesi sedang berjalan")
                Spacer(Modifier.height(6.dp))
                Text("Tekan tombol END di lampu untuk berhenti.", fontSize = 14.sp, color = FL.Muted)
            }
            armedMinutes != null -> ArmedCard(armedMinutes, live, online, onChangeTimer = onOpenTimer, onCancel = onCancelArm)
            device != null -> FlCard {
                CardTitle("Siap belajar?")
                Spacer(Modifier.height(4.dp))
                Text("Atur timer, taruh HP di dock, lalu tekan tombol START di lampu.", fontSize = 14.sp, color = FL.Muted)
                Spacer(Modifier.height(12.dp))
                Button(
                    onClick = onOpenTimer,
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth().height(52.dp),
                ) { Text("Mulai sesi fokus", fontWeight = FontWeight.Bold, fontSize = 16.sp) }
                if (blocked != null) {
                    Spacer(Modifier.height(8.dp))
                    Text(blocked, fontSize = 12.sp, color = FL.Muted)
                }
            }
        }

        // ---------- Cincin timer (warna mengikuti prediksi ML) ----------
        val remaining = if (online) live?.displayRemainingS(nowMs) else null
        val target = live?.targetS
        val fraction = if (remaining != null && target != null && target > 0) remaining.toFloat() / target else 0f
        val state = live?.state
        Box(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp))
                .background(Brush.verticalGradient(listOf(Color(0xFF14958A), FL.Teal, FL.TealDark))).padding(vertical = 22.dp),
            contentAlignment = Alignment.Center,
        ) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                LampRing(
                    fraction = fraction,
                    ringColor = if (pred != null) cc.dot else Color.White,
                    glow = (if (pred != null) cc.dot else Color.White).copy(alpha = 0.18f),
                    timer = Fmt.timer(remaining ?: target),
                    sub = when {
                        !online -> "lampu offline"
                        state != null -> Fmt.STATE_LABEL[state] ?: state
                        else -> "menunggu data"
                    },
                )
            }
        }

        // ---------- Prediksi model ML ----------
        FlCard(color = cc.bg) {
            Text("Kondisi belajar sekarang", fontSize = 12.sp, color = cc.fg)
            Text(cc.title, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, color = cc.fg)
            if (pred != null) {
                Text(
                    "Keyakinan ${(pred.confidence * 100).toInt()}% · oleh ${Fmt.SOURCE_LABEL[pred.source] ?: pred.source}",
                    fontSize = 13.sp, color = cc.fg,
                )
            } else {
                Text("Prediksi muncul saat lampu online dan mengirim data sensor.", fontSize = 13.sp, color = FL.Muted)
            }
        }

        // ---------- Sensor ----------
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            MiniStat("Jarak", live?.distanceCm?.takeIf { online }?.let { "${it.toInt()} cm" } ?: "-", Modifier.weight(1f))
            MiniStat("Cahaya", live?.lightPct?.takeIf { online }?.let { "$it%" } ?: "-", Modifier.weight(1f))
            MiniStat("HP di dock", when (live?.dock?.takeIf { online }) { true -> "Ya"; false -> "Tidak"; null -> "-" }, Modifier.weight(1f))
        }

        // ---------- Kejadian terbaru ----------
        FlCard {
            CardTitle("Kejadian terbaru")
            Spacer(Modifier.height(6.dp))
            val events = live?.events.orEmpty()
            if (events.isEmpty()) Text("Belum ada kejadian.", fontSize = 14.sp, color = FL.Muted)
            events.forEach { e ->
                Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(Fmt.EVENT_LABEL[e.type] ?: e.type, fontSize = 14.sp, color = FL.Ink, modifier = Modifier.weight(1f))
                    Text(e.timeWib + (if (e.by == "ml") " · ML" else ""), fontSize = 12.sp, color = FL.Muted)
                }
            }
        }
        Spacer(Modifier.height(8.dp))
    }
}
