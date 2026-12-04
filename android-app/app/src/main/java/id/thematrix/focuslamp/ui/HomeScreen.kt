package id.thematrix.focuslamp.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import id.thematrix.focuslamp.core.BridgeStatus
import id.thematrix.focuslamp.core.Device
import id.thematrix.focuslamp.core.Fmt
import id.thematrix.focuslamp.core.Gamification
import id.thematrix.focuslamp.core.LiveState
import id.thematrix.focuslamp.core.Profile
import id.thematrix.focuslamp.core.Schedule
import id.thematrix.focuslamp.core.Session
import id.thematrix.focuslamp.core.WIB
import id.thematrix.focuslamp.core.WeeklyStats
import java.time.Instant
import java.time.LocalDate

@Composable
fun HomeScreen(
    profile: Profile?,
    weekly: WeeklyStats?,
    gam: Gamification?,
    device: Device?,
    live: LiveState?,
    bridge: BridgeStatus,
    sessions: List<Session>,
    nowMs: Long,
    schedule: Schedule?,
    tip: String?,
    onStartFocus: () -> Unit,
    onScanQr: () -> Unit,
    onOpenLive: () -> Unit,
    onOpenHistory: () -> Unit,
) {
    val hour = Instant.ofEpochMilli(nowMs).atZone(WIB).hour
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(Fmt.longDate(LocalDate.now(WIB)), color = FL.Muted, fontSize = 13.sp)
        Text("${Fmt.greeting(hour)}, ${profile?.firstName ?: ""}", fontSize = 24.sp, fontWeight = FontWeight.ExtraBold, color = FL.Ink)
        BridgeBanner(bridge, nowMs)

        // ---------- Progres hari ini (kartu teal) ----------
        val goal = weekly?.dailyGoalMin ?: profile?.dailyGoalMin ?: 60
        val today = weekly?.todayFocusMin ?: 0.0
        val pct = weekly?.todayGoalPct ?: 0.0
        FlCard(color = FL.Teal) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text("Progres Hari Ini", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 18.sp)
                Chip("${today.toInt()} / $goal mnt", Color.White.copy(alpha = 0.16f), Color.White)
            }
            Spacer(Modifier.height(14.dp))
            ProgressBar((pct / 100).toFloat(), Color.White, Color.White.copy(alpha = 0.2f))
            Spacer(Modifier.height(14.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                MiniStat("Menit fokus", "${today.toInt()}m", Modifier.weight(1f), dark = true)
                MiniStat("Sesi tuntas", "${weekly?.todayCompleted ?: 0}", Modifier.weight(1f), dark = true)
                MiniStat("Target", "${goal}m", Modifier.weight(1f), dark = true)
            }
            Spacer(Modifier.height(12.dp))
            Button(
                onClick = onStartFocus, modifier = Modifier.fillMaxWidth().height(48.dp),
                colors = ButtonDefaults.buttonColors(containerColor = Color.White, contentColor = FL.Teal),
            ) { Text("Mulai Sesi Fokus", fontWeight = FontWeight.Bold) }
        }

        // ---------- Saran untukmu (dari riwayatmu sendiri) ----------
        FlCard(color = FL.TealSoft) {
            CardTitle("Saran untukmu", FL.TealDark)
            Spacer(Modifier.height(6.dp))
            if (schedule?.ok == true) {
                schedule.bestDay?.let {
                    Text("Hari paling fokusmu: $it", fontSize = 14.sp, fontWeight = FontWeight.Bold, color = FL.TealDark)
                    Spacer(Modifier.height(4.dp))
                }
                schedule.lines.forEach { Text("• $it", fontSize = 14.sp, color = FL.Ink) }
            } else {
                Text(schedule?.message ?: "Saran muncul setelah kamu belajar beberapa kali.", fontSize = 14.sp, color = FL.TealDark)
            }
            tip?.let {
                Spacer(Modifier.height(8.dp))
                Text(it, fontSize = 13.sp, color = FL.Muted)
            }
        }

        // ---------- Status lampu ----------
        FlCard {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                CardTitle("Status Lampu")
                OnlineChip(live?.isOnline(nowMs) == true)
            }
            Spacer(Modifier.height(8.dp))
            if (device == null) {
                Text("Belum ada lampu. Scan QR di bawah lampu, lalu taruh HP di dock dalam 2 menit.", fontSize = 14.sp, color = FL.Muted)
                Spacer(Modifier.height(8.dp))
                Button(onClick = onScanQr, modifier = Modifier.fillMaxWidth()) { Text("Scan QR lampu", fontWeight = FontWeight.Bold) }
            } else {
                val state = live?.state ?: device.lastState
                Text("${device.name} (${device.code})", fontWeight = FontWeight.SemiBold, color = FL.Ink)
                Text("Status: ${Fmt.STATE_LABEL[state] ?: state}", fontSize = 14.sp, color = FL.Muted)
                live?.prediction?.let {
                    val c = classColor(it.label)
                    Spacer(Modifier.height(8.dp))
                    Chip("${c.title} · ${(it.confidence * 100).toInt()}%", c.bg, c.fg, c.dot)
                }
            }
        }

        // ---------- Kebiasaan ----------
        FlCard {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                CardTitle("Kebiasaan & Progres")
                Text("${gam?.badges?.size ?: 0}/4 badge", fontSize = 13.sp, color = FL.Muted, fontWeight = FontWeight.SemiBold)
            }
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                MiniStat("Streak", "${gam?.currentStreak ?: 0} hari", Modifier.weight(1f))
                MiniStat("Focus Score", "${gam?.focusScore ?: 0}", Modifier.weight(1f))
                MiniStat("Sesi minggu ini", "${weekly?.weekSessions ?: 0}", Modifier.weight(1f))
            }
            Spacer(Modifier.height(12.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text("Sesi tuntas minggu ini", fontSize = 13.sp, color = FL.Muted)
                Text("${(weekly?.weekCompletionPct ?: 0.0).toInt()}%", fontSize = 13.sp, fontWeight = FontWeight.Bold)
            }
            Spacer(Modifier.height(6.dp))
            ProgressBar(((weekly?.weekCompletionPct ?: 0.0) / 100).toFloat(), FL.Teal, FL.TealSoft)
        }

        // ---------- Aktivitas terbaru ----------
        FlCard {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                CardTitle("Aktivitas Terbaru")
                Text("Lihat semua", color = FL.Teal, fontWeight = FontWeight.Bold, fontSize = 13.sp,
                    modifier = Modifier.onTap(onOpenHistory).padding(4.dp))
            }
            Spacer(Modifier.height(6.dp))
            val recent = sessions.takeLast(4).reversed()
            if (recent.isEmpty()) Text("Belum ada sesi. Tekan Mulai Sesi Fokus di atas untuk memulai.", fontSize = 14.sp, color = FL.Muted)
            recent.forEach { SessionRow(it) }
        }
        Spacer(Modifier.height(8.dp))
    }
}

@Composable
fun SessionRow(s: Session, onClick: (() -> Unit)? = null) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 6.dp).let { if (onClick != null) it.onTap(onClick) else it },
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(Fmt.sessionTime(s.startTs), fontWeight = FontWeight.SemiBold, fontSize = 14.sp, color = FL.Ink)
            Text(
                "${s.focusMin.toInt()} dari ${s.targetMin.toInt()} menit" + (s.userEndTag?.let { " · $it" } ?: ""),
                fontSize = 12.sp, color = FL.Muted,
            )
        }
        if (s.completed) Chip("Tuntas", Color(0xFFE3F6EC), Color(0xFF1E7A4C))
        else Chip(Fmt.RESULT_LABEL[s.result] ?: s.result, Color(0xFFFDE8E8), FL.Danger)
    }
    Spacer(Modifier.fillMaxWidth().height(1.dp).background(FL.Line))
}
