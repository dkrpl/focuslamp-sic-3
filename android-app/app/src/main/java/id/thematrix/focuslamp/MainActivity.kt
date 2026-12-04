package id.thematrix.focuslamp

import android.app.Application
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import com.google.firebase.database.FirebaseDatabase
import id.thematrix.focuslamp.ui.FocusLampRoot
import id.thematrix.focuslamp.ui.FocusLampTheme

class FocusLampApp : Application() {
    override fun onCreate() {
        super.onCreate()
        // Simpan salinan data di HP: riwayat tetap tampil walau sinyal putus sebentar
        runCatching { FirebaseDatabase.getInstance().setPersistenceEnabled(true) }
    }
}

class MainActivity : ComponentActivity() {
    private val vm: MainViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            FocusLampTheme {
                FocusLampRoot(vm)
            }
        }
    }
}
