package id.thematrix.focuslamp.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import id.thematrix.focuslamp.core.BridgeStatus
import id.thematrix.focuslamp.core.DayStat
import id.thematrix.focuslamp.core.Fmt

@Composable
fun FlCard(
    modifier: Modifier = Modifier,
    color: Color = Color.White,
    content: @Composable ColumnScope.() -> Unit,
) {
    Card(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = color),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp),
    ) {
        Column(Modifier.padding(16.dp), content = content)
    }
}

@Composable
fun CardTitle(text: String, color: Color = FL.Ink) {
    Text(text, fontWeight = FontWeight.Bold, fontSize = 16.sp, color = color)
}

@Composable
fun Dot(color: Color, size: Dp = 8.dp) {
    Box(Modifier.size(size).clip(CircleShape).background(color))
}

@Composable
fun Chip(text: String, bg: Color, fg: Color, dot: Color? = null) {
    Row(
        Modifier.clip(RoundedCornerShape(50)).background(bg).padding(horizontal = 10.dp, vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        if (dot != null) Dot(dot)
        Text(text, color = fg, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
fun OnlineChip(online: Boolean) {
    if (online) Chip("Online", Color(0xFFE3F6EC), Color(0xFF1E7A4C), FL.Ok)
    else Chip("Offline", Color(0xFFF1F5F4), FL.Muted, FL.Off)
}

/** Kotak angka kecil (Menit fokus, Streak, dll). */
@Composable
fun MiniStat(label: String, value: String, modifier: Modifier = Modifier, dark: Boolean = false) {
    Column(
        modifier
            .clip(RoundedCornerShape(14.dp))
            .background(if (dark) Color.White.copy(alpha = 0.12f) else FL.Bg)
            .padding(12.dp),
    ) {
        Text(label, fontSize = 12.sp, color = if (dark) Color(0xFFD7F3EA) else FL.Muted)
        Text(value, fontSize = 19.sp, fontWeight = FontWeight.ExtraBold, color = if (dark) Color.White else FL.Ink)
    }
}

@Composable
fun ProgressBar(fraction: Float, color: Color, track: Color, modifier: Modifier = Modifier) {
    Box(modifier.fillMaxWidth().height(10.dp).clip(RoundedCornerShape(50)).background(track)) {
        Box(
            Modifier.fillMaxWidth(fraction.coerceIn(0.02f, 1f)).height(10.dp)
                .clip(RoundedCornerShape(50)).background(color),
        )
    }
}

/** Banner bila jembatan (dashboard web) sedang mati — kontrol lampu & AI tidak bisa dipakai. */
@Composable
fun BridgeBanner(bridge: BridgeStatus, nowMs: Long) {
    if (bridge.isAlive(nowMs)) return
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Color(0xFFFFF4DB)).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Dot(FL.Warn, 10.dp)
        Text(
            "Server FocusLamp sedang tidak aktif (terakhir aktif ${Fmt.ago(nowMs, bridge.lastSeenMs)}). " +
                "Data live, timer, dan Tanya AI berjalan lagi setelah server menyala. Hubungi admin bila lama.",
            fontSize = 13.sp, color = Color(0xFF8A5A00),
        )
    }
}

/** Ajakan menyalakan Focus Shield bila mati atau izin Jangan Ganggu belum diberikan. */
@Composable
fun ShieldBanner(onFix: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(FL.TealSoft).padding(start = 12.dp, end = 4.dp, top = 6.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Dot(FL.Teal, 10.dp)
        Text(
            "HP belum otomatis senyap saat sesi fokus. Beri izin Jangan Ganggu sekali saja.",
            fontSize = 13.sp, color = FL.TealDark, modifier = Modifier.weight(1f),
        )
        TextButton(onClick = onFix) { Text("Aktifkan", fontWeight = FontWeight.Bold) }
    }
}

/** Lingkaran timer seperti cincin lampu di dashboard web. */
@Composable
fun LampRing(
    fraction: Float,
    ringColor: Color,
    glow: Color,
    timer: String,
    sub: String,
    modifier: Modifier = Modifier,
    size: Dp = 210.dp,
) {
    Box(modifier.size(size), contentAlignment = Alignment.Center) {
        Canvas(Modifier.size(size)) {
            val stroke = 16.dp.toPx()
            val inset = stroke / 2 + 6.dp.toPx()
            val arcSize = Size(this.size.width - inset * 2, this.size.height - inset * 2)
            drawCircle(glow, radius = this.size.minDimension / 2)
            drawArc(Color.White.copy(alpha = 0.35f), -90f, 360f, false, Offset(inset, inset), arcSize, style = Stroke(stroke))
            drawArc(ringColor, -90f, 360f * fraction.coerceIn(0f, 1f), false, Offset(inset, inset), arcSize,
                style = Stroke(stroke, cap = StrokeCap.Round))
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(timer, fontSize = 40.sp, fontWeight = FontWeight.ExtraBold, color = Color.White)
            Text(sub, fontSize = 13.sp, color = Color(0xFFD7F3EA), textAlign = TextAlign.Center)
        }
    }
}

/** Grafik batang 7 hari + garis target harian. */
@Composable
fun WeekBars(days: List<DayStat>, goalMin: Int, modifier: Modifier = Modifier) {
    val maxVal = maxOf(goalMin.toDouble(), days.maxOfOrNull { it.focusMin } ?: 0.0, 1.0)
    Column(modifier) {
        Canvas(Modifier.fillMaxWidth().height(140.dp)) {
            val n = days.size.coerceAtLeast(1)
            val slot = size.width / n
            val barW = slot * 0.55f
            days.forEachIndexed { i, d ->
                val h = (d.focusMin / maxVal * size.height).toFloat()
                val reached = d.focusMin >= goalMin
                drawRoundRect(
                    color = if (reached) FL.Teal else Color(0xFF8CCFC4),
                    topLeft = Offset(i * slot + (slot - barW) / 2, size.height - h),
                    size = Size(barW, h),
                    cornerRadius = androidx.compose.ui.geometry.CornerRadius(8.dp.toPx()),
                )
            }
            val goalY = (size.height - goalMin / maxVal * size.height).toFloat()
            drawLine(FL.Warn, Offset(0f, goalY), Offset(size.width, goalY), strokeWidth = 2.dp.toPx())
        }
        Spacer(Modifier.height(6.dp))
        Row(Modifier.fillMaxWidth()) {
            days.forEach { d ->
                Text(d.dayLabel, Modifier.weight(1f), fontSize = 11.sp, color = FL.Muted, textAlign = TextAlign.Center)
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Box(Modifier.width(14.dp).height(2.dp).background(FL.Warn))
            Text("target harian $goalMin menit", fontSize = 11.sp, color = FL.Muted)
        }
    }
}

@Composable
fun SectionGap() = Spacer(Modifier.height(12.dp))

/** Area yang bisa diketuk (teks/baris). */
fun Modifier.onTap(onClick: () -> Unit): Modifier = this.clickable(onClick = onClick)
