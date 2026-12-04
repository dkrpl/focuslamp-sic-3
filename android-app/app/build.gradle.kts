plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    // Membaca app/google-services.json (unduh dari Firebase Console, lihat android-app/README.md)
    id("com.google.gms.google-services")
}

android {
    namespace = "id.thematrix.focuslamp"
    compileSdk = 35

    defaultConfig {
        applicationId = "id.thematrix.focuslamp"
        minSdk = 26          // Android 8.0 ke atas
        targetSdk = 35
        versionCode = 1
        versionName = "1.0-stage3"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2025.01.00")
    implementation(composeBom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-core")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")

    // Firebase (paket gratis Spark): akun + Realtime Database + Cloud Messaging. Tidak ada kunci AI di aplikasi.
    implementation(platform("com.google.firebase:firebase-bom:33.7.0"))
    implementation("com.google.firebase:firebase-auth")
    implementation("com.google.firebase:firebase-database")
    // Push data dari dashboard untuk Focus Shield (Jangan Ganggu otomatis walau aplikasi ditutup)
    implementation("com.google.firebase:firebase-messaging")
    // Scan QR di bawah lampu (pemindai bawaan Google Play Services, tanpa izin kamera)
    implementation("com.google.android.gms:play-services-code-scanner:16.1.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.9.0")

    debugImplementation("androidx.compose.ui:ui-tooling")
    testImplementation("junit:junit:4.13.2")
}
