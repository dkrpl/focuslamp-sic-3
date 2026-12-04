package id.thematrix.focuslamp.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Face
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.TextButton
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import id.thematrix.focuslamp.MainViewModel
import id.thematrix.focuslamp.core.Commands

private enum class Tab(val label: String, val icon: ImageVector) {
    Home("Beranda", Icons.Filled.Home),
    Live("Live", Icons.Filled.PlayArrow),
    History("Riwayat", Icons.Filled.DateRange),
    Chat("Tanya AI", Icons.Filled.Face),
    Profile("Profil", Icons.Filled.Person),
}

/** Akar aplikasi: layar masuk bila belum login, selain itu 5 tab utama. */
@Composable
fun FocusLampRoot(vm: MainViewModel) {
    val uid by vm.uid.collectAsStateWithLifecycle()
    if (uid == null) {
        val auth by vm.authUi.collectAsStateWithLifecycle()
        AuthScreen(
            ui = auth,
            onSignIn = vm::signIn,
            onRegister = vm::register,
            onReset = { vm.resetPassword(it) },
        )
    } else {
        MainTabs(vm)
    }
}

@Composable
private fun MainTabs(vm: MainViewModel) {
    var tab by rememberSaveable { mutableStateOf(Tab.Home) }
    val context = LocalContext.current
    val snackbar = remember { SnackbarHostState() }

    val profile by vm.profile.collectAsStateWithLifecycle()
    val devices by vm.devices.collectAsStateWithLifecycle()
    val selectedCode by vm.selectedCode.collectAsStateWithLifecycle()
    val live by vm.live.collectAsStateWithLifecycle()
    val bridge by vm.bridge.collectAsStateWithLifecycle()
    val sessions by vm.sessions.collectAsStateWithLifecycle()
    val weekly by vm.weekly.collectAsStateWithLifecycle()
    val gam by vm.gamification.collectAsStateWithLifecycle()
    val messages by vm.chatMessages.collectAsStateWithLifecycle()
    val chatBusy by vm.chatBusy.collectAsStateWithLifecycle()
    val cmdBusy by vm.commandBusy.collectAsStateWithLifecycle()
    val shieldAccess by vm.shieldAccess.collectAsStateWithLifecycle()
    val toast by vm.toast.collectAsStateWithLifecycle()
    val nowMs by vm.nowMs.collectAsStateWithLifecycle()
    val schedule by vm.schedule.collectAsStateWithLifecycle()
    val tip by vm.tip.collectAsStateWithLifecycle()
    val device = devices.firstOrNull { it.code == selectedCode }

    LaunchedEffect(toast) {
        toast?.let { snackbar.showSnackbar(it); vm.clearToast() }
    }

    // Kembali dari Pengaturan (memberi / mencabut izin Jangan Ganggu): cek ulang izinnya.
    // Saat sesi berjalan dan pengguna sempat keluar lewat jalan darurat Android, kunci dipasang lagi.
    val activity = context.findActivity()
    val lockActive by vm.lockActive.collectAsStateWithLifecycle()
    LifecycleResumeEffect(lockActive) {
        vm.refreshShieldAccess()
        activity?.setAppPinned(lockActive)
        onPauseOrDispose { }
    }
    LaunchedEffect(lockActive) { activity?.setAppPinned(lockActive) }
    val openShieldSettings = { context.startActivity(vm.shield.accessSettingsIntent()) }

    // ---------- Scan QR lampu (pemindai Google Play Services: tidak perlu izin kamera) ----------
    val pairStatus by vm.pairStatus.collectAsStateWithLifecycle()
    val scanQr: () -> Unit = {
        val options = GmsBarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build()
        GmsBarcodeScanning.getClient(context, options).startScan()
            .addOnSuccessListener { vm.pair(it.rawValue) }
            .addOnFailureListener { vm.toast.value = "Pemindai QR belum bisa dibuka. Pastikan Google Play Services aktif." }
    }
    pairStatus?.let { st ->
        PairDialog(st, nowMs, onScanAgain = { vm.closePair(); scanQr() }, onClose = { vm.closePair() })
    }

    // ---------- Alur sesi: atur timer -> Siap -> izin Jangan Ganggu (sekali) ----------
    val armedMinutes by vm.armedMinutes.collectAsStateWithLifecycle()
    var showTimer by rememberSaveable { mutableStateOf(false) }
    var askShield by rememberSaveable { mutableStateOf(false) }
    val openTimer = { tab = Tab.Live; showTimer = true }
    if (showTimer) {
        TimerDialog(
            busy = cmdBusy,
            blocked = Commands.blockedReason(bridge, nowMs, device != null),
            onReady = { m -> vm.arm(m) { ok -> if (ok) { showTimer = false; if (!vm.shield.hasAccess) askShield = true } } },
            onDismiss = { showTimer = false },
        )
    }
    if (askShield) {
        ShieldPermissionDialog(onOpen = { askShield = false; openShieldSettings() }, onSkip = { askShield = false })
    }

    // ---------- Sesi berjalan: layar terkunci, tanpa menu bawah ----------
    if (lockActive) {
        Box(Modifier.fillMaxSize()) {
            FocusLockScreen(live, nowMs, onEmergency = { vm.emergencyUnlock() })
            SnackbarHost(snackbar, Modifier.align(Alignment.BottomCenter))
        }
        return
    }

    Scaffold(
        snackbarHost = { SnackbarHost(snackbar) },
        bottomBar = {
            NavigationBar {
                Tab.entries.forEach { t ->
                    NavigationBarItem(
                        selected = tab == t,
                        onClick = { tab = t },
                        icon = { Icon(t.icon, contentDescription = t.label) },
                        label = { Text(t.label) },
                    )
                }
            }
        },
    ) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) {
            if (profile == null) {
                CircularProgressIndicator(Modifier.align(Alignment.Center))
                return@Box
            }
            when (tab) {
                Tab.Home -> HomeScreen(profile, weekly, gam, device, live, bridge, sessions, nowMs, schedule, tip,
                    onStartFocus = openTimer, onScanQr = scanQr,
                    onOpenLive = { tab = Tab.Live }, onOpenHistory = { tab = Tab.History })
                Tab.Live -> LiveScreen(device, live, bridge, nowMs, cmdBusy, armedMinutes,
                    onOpenTimer = openTimer, onCancelArm = { vm.cancelArm() }, onScanQr = scanQr)
                Tab.History -> HistoryScreen(weekly, gam, sessions, onTag = { id, tag -> vm.tagSession(id, tag) })
                Tab.Chat -> ChatScreen(messages, bridge, nowMs, chatBusy, onAsk = { vm.ask(it) })
                Tab.Profile -> ProfileScreen(
                    profile = profile, devices = devices, selectedCode = selectedCode, bridge = bridge, nowMs = nowMs,
                    shieldHasAccess = shieldAccess,
                    onSelectDevice = { vm.selectDevice(it) },
                    onSave = { n, g -> vm.saveProfile(n, g) },
                    onOpenShieldSettings = { openShieldSettings() },
                    onScanQr = scanQr,
                    onSignOut = { vm.signOut() },
                )
            }
        }
    }
}
