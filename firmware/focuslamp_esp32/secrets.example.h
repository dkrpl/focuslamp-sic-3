#pragma once
// =====================================================================
//  Salin file ini menjadi `secrets.h` di folder yang sama lalu isi
//  kredensial WiFi 2,4 GHz dan akun perangkat EMQX Anda.
//  File `secrets.h` sudah masuk .gitignore (jangan di-commit ke GitHub).
// =====================================================================

// WiFi 2,4 GHz (ESP32 tidak mendukung 5 GHz)
#define DEFAULT_WIFI_SSID "ISI_NAMA_WIFI_2_4GHZ"
#define DEFAULT_WIFI_PASS "ISI_PASSWORD_WIFI"

// Kode unik perangkat lampu
#define DEVICE_CODE "fl-01"

// Broker MQTT EMQX Serverless (TLS port 8883)
#define MQTT_BROKER_HOST "ISI_ADDRESS_EMQX_ANDA.ala.asia-southeast1.emqxsl.com"
#define MQTT_BROKER_PORT 8883
#define MQTT_DEVICE_USER "ISI_USERNAME_EMQX_PERANGKAT"
#define MQTT_DEVICE_PASS "ISI_PASSWORD_EMQX_PERANGKAT"

// 1 = verifikasi sertifikat EMQX Root CA (disarankan), 0 = tanpa verifikasi CA
#define USE_EMQX_ROOT_CA 1
