package id.thematrix.focuslamp.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import id.thematrix.focuslamp.core.Fmt
import id.thematrix.focuslamp.core.Gamification
import id.thematrix.focuslamp.core.Session
import id.thematrix.focuslamp.core.WeeklyStats

@Composable
fun HistoryScreen(
    weekly: WeeklyStats?,
    gam: Gamification?,
    sessions: List<Session>,
    onTag: (String, String) -> Unit,
) {
    var tagging by remember { mutableStateOf<Session?>(null) }
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Riwayat & Progres", fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, color = FL.Ink)
        Text("Angka di sini dihitung dengan rumus yang sama dengan dashboard web.", fontSize = 13.sp, color = FL.Muted)

        FlCard {
            CardTitle("7 hari terakhir (menit fokus)")
            Spacer(Modifier.height(10.dp))
            if (weekly != null) WeekBars(weekly.days, weekly.dailyGoalMin)
            Spacer(Modifier.height(12.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                MiniStat("Total menit", "${(weekly?.weekFocusMin ?: 0.0).toInt()}", Modifier.weight(1f))
                MiniStat("Sesi", "${weekly?.weekSessions ?: 0}", Modifier.weight(1f))
                MiniStat("Tuntas", "${(weekly?.weekCompletionPct ?: 0.0).toInt()}%", Modifier.weight(1f))
            }
        }

        FlCard {
            CardTitle("Pencapaian")
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                MiniStat("Streak", "${gam?.currentStreak ?: 0} hari", Modifier.weight(1f))
                MiniStat("Terpanjang", "${gam?.longestStreak ?: 0} hari", Modifier.weight(1f))
                MiniStat("Focus Score", "${gam?.focusScore ?: 0}", Modifier.weight(1f))
            }
            Spacer(Modifier.height(8.dp))
            val badges = gam?.badges.orEmpty()
            Text(if (badges.isEmpty()) "Belum ada badge. Tuntaskan sesi pertamamu!" else "Badge: " + badges.joinToString(" · "),
                fontSize = 13.sp, color = FL.Muted)
        }

        FlCard {
            CardTitle("Semua sesi")
            Text("Ketuk sesi yang tidak tuntas untuk mencatat alasannya.", fontSize = 12.sp, color = FL.Muted)
            Spacer(Modifier.height(6.dp))
            if (sessions.isEmpty()) Text("Belum ada sesi tercatat.", fontSize = 14.sp, color = FL.Muted)
            sessions.reversed().take(50).forEach { s ->
                SessionRow(s, onClick = if (!s.completed) ({ tagging = s }) else null)
            }
        }
        Spacer(Modifier.height(8.dp))
    }

    tagging?.let { s ->
        AlertDialog(
            onDismissRequest = { tagging = null },
            title = { Text("Kenapa sesi berhenti?") },
            text = {
                Column {
                    Text("${Fmt.sessionTime(s.startTs)} · ${s.focusMin.toInt()} dari ${s.targetMin.toInt()} menit", fontSize = 13.sp, color = FL.Muted)
                    Spacer(Modifier.height(6.dp))
                    Fmt.END_TAGS.forEach { tag ->
                        TextButton(onClick = { onTag(s.id, tag); tagging = null }) { Text(tag) }
                    }
                }
            },
            confirmButton = {},
            dismissButton = { TextButton(onClick = { tagging = null }) { Text("Batal") } },
        )
    }
}
