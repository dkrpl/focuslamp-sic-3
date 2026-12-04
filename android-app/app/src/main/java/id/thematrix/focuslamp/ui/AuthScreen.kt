package id.thematrix.focuslamp.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import id.thematrix.focuslamp.AuthUi
import id.thematrix.focuslamp.R
import id.thematrix.focuslamp.core.Validate
import kotlinx.coroutines.delay

private val CAPTIONS = listOf(
    "Fokus Optimal" to "Duduk tenang dan HP di dock: lampu putih stabil",
    "Cahaya Kurang" to "Ruangan gelap: lampu otomatis lebih terang",
    "Terganggu" to "Gelisah atau HP diangkat: lampu kuning berkedip",
    "Meninggalkan Meja" to "Tidak ada di meja: timer otomatis dijeda",
)

@Composable
fun AuthScreen(
    ui: AuthUi,
    onSignIn: (String, String) -> Unit,
    onRegister: (email: String, username: String, fullName: String, password: String) -> Unit,
    onReset: (String) -> Unit,
) {
    var register by rememberSaveable { mutableStateOf(false) }
    var email by rememberSaveable { mutableStateOf("") }
    var password by rememberSaveable { mutableStateOf("") }
    var username by rememberSaveable { mutableStateOf("") }
    var fullName by rememberSaveable { mutableStateOf("") }
    var localError by remember { mutableStateOf<String?>(null) }
    var cap by remember { mutableIntStateOf(0) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(4_500); cap = (cap + 1) % CAPTIONS.size
        }
    }

    Column(
        Modifier.fillMaxSize().background(FL.Bg).verticalScroll(rememberScrollState()).imePadding(),
    ) {
        // ---------- Panel maskot (teal) ----------
        Box(
            Modifier.fillMaxWidth().height(if (register) 230.dp else 330.dp)
                .background(Brush.verticalGradient(listOf(Color(0xFF14958A), FL.Teal, FL.TealDark))),
        ) {
            Text(
                "SIC Batch 8 · Stage 3", Modifier.statusBarsPadding().padding(16.dp),
                color = Color.White.copy(alpha = 0.85f), fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
            )
            Image(
                painter = painterResource(R.drawable.karakter),
                contentDescription = "Maskot FocusLamp: siswa berjaket hijau di samping lampu FocusLamp",
                contentScale = ContentScale.Fit,
                modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(if (register) 190.dp else 280.dp)
                    .offset(y = 24.dp),
            )
            if (!register) {
                val (title, desc) = CAPTIONS[cap]
                Column(
                    Modifier.align(Alignment.BottomStart).padding(start = 16.dp, end = 16.dp, bottom = 40.dp)
                        .clip(RoundedCornerShape(14.dp)).background(Color.Black.copy(alpha = 0.28f)).padding(10.dp),
                ) {
                    Text(title, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                    Text(desc, color = Color.White.copy(alpha = 0.9f), fontSize = 12.sp)
                }
            }
        }

        // ---------- Lembar form (putih, naik menutupi panel) ----------
        Column(
            Modifier.fillMaxWidth().offset(y = (-24).dp)
                .clip(RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)).background(Color.White)
                .padding(horizontal = 22.dp, vertical = 22.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Text("FocusLamp", color = FL.Teal, fontWeight = FontWeight.ExtraBold, fontSize = 15.sp)
            Text(
                if (register) "Buat Akun Baru" else "Hai, Pejuang Fokus!",
                fontSize = 26.sp, fontWeight = FontWeight.ExtraBold, color = FL.Ink,
            )
            Text(
                if (register) "Gratis. Satu akun untuk semua fitur FocusLamp." else "Masuk dengan email atau username akun FocusLamp-mu.",
                fontSize = 14.sp, color = FL.Muted,
            )
            if (register) {
                OutlinedTextField(fullName, { fullName = it }, Modifier.fillMaxWidth(), label = { Text("Nama lengkap") }, singleLine = true)
                OutlinedTextField(username, { username = it.lowercase().trim() }, Modifier.fillMaxWidth(),
                    label = { Text("Username") }, placeholder = { Text("minimal 3 huruf") }, singleLine = true)
            }
            OutlinedTextField(
                email, { email = it.trim() }, Modifier.fillMaxWidth(),
                label = { Text(if (register) "Email" else "Email atau username") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
            )
            OutlinedTextField(
                password, { password = it }, Modifier.fillMaxWidth(), label = { Text("Password") }, singleLine = true,
                placeholder = { Text("minimal 6 karakter") },
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            )

            val message = localError ?: ui.error
            if (message != null) Text(message, color = FL.Danger, fontSize = 13.sp)
            if (ui.info != null) Text(ui.info, color = FL.Teal, fontSize = 13.sp)

            Button(
                onClick = {
                    localError = if (register) {
                        Validate.email(email) ?: Validate.username(username) ?: Validate.password(password)
                    } else {
                        Validate.login(email) ?: Validate.password(password)
                    }
                    if (localError == null) {
                        if (register) onRegister(email, username, fullName, password) else onSignIn(email, password)
                    }
                },
                enabled = !ui.busy,
                modifier = Modifier.fillMaxWidth().height(50.dp),
            ) {
                if (ui.busy) CircularProgressIndicator(Modifier.size(22.dp), color = Color.White, strokeWidth = 2.dp)
                else Text(if (register) "Buat Akun" else "Masuk", fontWeight = FontWeight.Bold)
            }

            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
                Text(if (register) "Sudah punya akun?" else "Belum punya akun?", color = FL.Muted, fontSize = 14.sp)
                TextButton(onClick = { register = !register; localError = null }) {
                    Text(if (register) "Masuk" else "Daftar", fontWeight = FontWeight.Bold)
                }
            }
            if (!register) {
                TextButton(
                    onClick = {
                        localError = Validate.login(email)?.let { "Isi email atau username dulu untuk menerima link ganti password." }
                        if (localError == null) onReset(email)
                    },
                    modifier = Modifier.align(Alignment.CenterHorizontally),
                ) { Text("Lupa password?", color = FL.Muted) }
            }
            Spacer(Modifier.height(8.dp))
            Text(
                "The Matrix Team · Universitas Nusantara PGRI Kediri · 2026", fontSize = 11.sp, color = FL.Off,
                modifier = Modifier.align(Alignment.CenterHorizontally),
            )
        }
    }
}
