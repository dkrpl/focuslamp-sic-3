// =====================================================================
//  FocusLamp Stage 3 (AI + IoT + Edge Impulse) - Arduino IDE Sketch
//  Samsung Innovation Campus Batch 8 - Team The Matrix
// ---------------------------------------------------------------------
//  Buka file ini langsung di Arduino IDE:
//    File -> Open -> firmware/focuslamp_esp32/focuslamp_esp32.ino
//  Board: ESP32 Dev Module (esp32 by Espressif Systems)
//  Library (install via Library Manager):
//    - PubSubClient (Nick O'Leary)
//    - Adafruit NeoPixel
//    - Adafruit GFX Library
//    - Adafruit SSD1306
//    - (Opsional Edge AI) Library .zip hasil ekspor Edge Impulse
//
//  Komponen Fisik (11 komponen utama FocusLamp Stage 3):
//    - HC-SR04: TRIG GPIO5, ECHO GPIO18 (wajib pembagi tegangan 5V -> 3,3V)
//    - LDR 2 kaki + resistor 10k: 3V3 -> LDR -> GPIO34 (ADC1) -> 10k -> GND
//    - Sensor Dock HP fisik: GPIO27 (INPUT_PULLUP, aktif LOW)
//    - Push button START (GPIO32) & END (GPIO33)
//    - NeoPixel Ring 16 LED: DIN GPIO4 (adaptor 5V 2A, kecerahan max 200)
//    - OLED SSD1306 128x64 I2C: SDA GPIO21, SCL GPIO22 (0x3C)
//    - Buzzer: GPIO25 | LED DOCK hijau: GPIO26 | LED NET kuning: GPIO13
// =====================================================================
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Adafruit_NeoPixel.h>
#include <Preferences.h>
#include <time.h>
#include <math.h>
#include "focus_logic.h"
#include "emqx_root_ca.h"

// Salin secrets.example.h -> secrets.h di folder sketch ini
#if __has_include("secrets.h")
  #include "secrets.h"
#else
  #include "secrets.example.h"
#endif

// Ubah menjadi 1 setelah install library .zip hasil ekspor Edge Impulse
// melalui Arduino IDE: Sketch -> Include Library -> Add .ZIP Library...
#define USE_EDGE_IMPULSE 1
#if USE_EDGE_IMPULSE
  // Sesuaikan nama header dengan nama proyek Edge Impulse Anda:
  #include <focuslamp_stage3_inferencing.h>
#endif

// ====================== 1. KONFIGURASI ======================
const bool USE_MQTT = true;            // false = mode offline / USB Serial saja
const bool LDR_BRIGHT_IS_LOW = false;   // Kalibrasi arah modul LDR fisik Anda
bool demoMode = false;                 // false = normal (25 mnt), true = cepat (2 mnt)
bool csvStreamMode = false;            // ketik `csv on` di Serial untuk rekam dataset real
bool sensorMonitor = true;             // tampilkan SEMUA data sensor tiap 1 detik (ketik `sensor off` untuk berhenti)
const uint32_t SENSOR_LOG_MS = 1000;
const uint32_t CSV_INTERVAL_MS = 2000; // 1 baris dataset tiap 2 detik (jendela fitur tidak tumpang tindih)

const uint16_t DURATION_PRESETS[] = {1, 2, 5, 10, 15, 20, 25, 30, 45, 60};

// ====================== 2. PIN / GPIO ======================
const int PIN_TRIG      = 5;
const int PIN_ECHO      = 18;
const int PIN_LDR       = 34;
const int PIN_DOCK      = 27;
const int PIN_BTN_START = 32;
const int PIN_BTN_END   = 33;
const int PIN_NEOPIXEL  = 4;
const int PIN_BUZZER    = 25;
const int PIN_LED_DOCK  = 26;
const int PIN_LED_NET   = 13;
const int NUM_PIXELS    = 16;

// ====================== 3. OBJEK GLOBAL ======================
struct Note { uint16_t freq; uint16_t ms; };
Adafruit_SSD1306 display(128, 64, &Wire, -1);
Adafruit_NeoPixel ring(NUM_PIXELS, PIN_NEOPIXEL, NEO_GRB + NEO_KHZ800);
WiFiClientSecure tlsClient;
PubSubClient mqtt(tlsClient);
Preferences prefs;
FocusCore core;

String wifiSsid = DEFAULT_WIFI_SSID;
String wifiPass = DEFAULT_WIFI_PASS;
String deviceCode = DEVICE_CODE;
String topicBase;

bool oledOk = false;
bool timeSynced = false;
bool wifiWasConnected = false;
bool mqttWasConnected = false;

uint32_t lastMqttAttempt = 0, lastWifiRetry = 0, lastFlush = 0;
uint32_t lastTelemetry = 0, lastDistRead = 0, lastLamp = 0, lastOled = 0, lastCsvLog = 0, lastSensorLog = 0;
float lastRawCm = 0.0f;                // bacaan HC-SR04 terakhir sebelum disaring median
uint32_t lastEdgeInfer = 0;

FocusState lastState = ST_IDLE;
bool lastPaused = false, lastLifted = false;
char sessionId[40] = "-";
unsigned long sessionStartEpoch = 0;

// Antrean rekap sesi saat koneksi WiFi/MQTT putus
const int OUTBOX_MAX = 8;
char outbox[OUTBOX_MAX][560];
int outboxCount = 0;

// Buffer jarak: 5 bacaan untuk median (tahan noise), 10 bacaan untuk standar deviasi (stabil vs gelisah)
float distBuf[5] = {55, 55, 55, 55, 55};
int distIdx = 0;
float distWin[10] = {55, 55, 55, 55, 55, 55, 55, 55, 55, 55};
int distWinIdx = 0;

float distanceCm = 55.0f;
float distanceStd = 0.0f;
float distanceDelta = 0.0f;
float idleBaselineCm = 55.0f;
int lightRaw = 1500;
// Perataan bacaan LDR: 1 sampel tiap 5 ms, dirata-rata halus (EMA) supaya
// getaran ADC ESP32 dan kedipan lampu ruangan tidak membuat nilai melompat.
const uint32_t LIGHT_SAMPLE_MS = 5;
const float LIGHT_SMOOTHING = 0.05f;   // makin kecil = makin halus tapi makin lambat
float lightFiltered = -1.0f;
uint32_t lastLightSampleMs = 0;
int brightness = 120;
bool dockOn = false;

// Hasil prediksi ML live (memicu aktuator fisik NeoPixel, OLED, Buzzer — bukan if-else manual)
MlFocusClass activeMlClass = ML_NONE;
MlFocusClass lastAnnouncedMlClass = ML_NONE;
float activeMlConfidence = 0.0f;
char activeMlSource[12] = "none";
uint32_t lastMlUpdateMs = 0;
uint32_t lastServerMlMs = 0;
bool hasServerMl = false;
const uint32_t SERVER_ML_TIMEOUT_MS = 10000;
const uint32_t ML_FRESH_TIMEOUT_MS = 15000;

bool pendingCmdStart = false, pendingCmdStop = false;
uint32_t pendingCmdDurationMs = 0;

// ====================== 4. TOMBOL & DOCK ======================
volatile bool startFlag = false, endFlag = false;
volatile uint32_t startLastIsr = 0, endLastIsr = 0;

void IRAM_ATTR onStartIsr() {
  uint32_t t = millis();
  if (t - startLastIsr > 250) { startFlag = true; startLastIsr = t; }
}
void IRAM_ATTR onEndIsr() {
  uint32_t t = millis();
  if (t - endLastIsr > 250) { endFlag = true; endLastIsr = t; }
}

bool dockRaw = false, dockStable = false;
uint32_t dockChangedAt = 0;
void readDock(uint32_t now) {
  bool r = digitalRead(PIN_DOCK) == LOW;
  if (r != dockRaw) { dockRaw = r; dockChangedAt = now; }
  if (now - dockChangedAt >= 50) dockStable = dockRaw;
  dockOn = dockStable;
}

// ====================== 5. SENSOR & EKSTRAKSI FITUR ML ======================
float readUltrasonicCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long dur = pulseIn(PIN_ECHO, HIGH, 30000UL);
  if (dur == 0) return 250.0f;
  float cm = dur * 0.0343f / 2.0f;
  return cm > 250.0f ? 250.0f : cm;
}

float median5(const float* v) {
  float a[5];
  for (int i = 0; i < 5; i++) a[i] = v[i];
  for (int i = 1; i < 5; i++) {
    float k = a[i]; int j = i - 1;
    while (j >= 0 && a[j] > k) { a[j + 1] = a[j]; j--; }
    a[j + 1] = k;
  }
  return a[2];
}

float computeStd10(const float* v) {
  float mean = 0.0f;
  for (int i = 0; i < 10; i++) mean += v[i];
  mean /= 10.0f;
  float var = 0.0f;
  for (int i = 0; i < 10; i++) {
    float d = v[i] - mean;
    var += d * d;
  }
  return sqrtf(var / 10.0f);
}

// ====================== 6. BUZZER ======================
const Note TONE_START[]       = {{1568, 100}, {0, 40}, {2093, 120}};
const Note TONE_LOW_LIGHT[]   = {{1319, 80}};
const Note TONE_DISTRACTED[]  = {{2200, 120}, {0, 70}, {2200, 120}};
const Note TONE_AWAY[]        = {{1500, 250}};
const Note TONE_DOCK[]        = {{2500, 100}, {0, 80}, {2500, 100}};
const Note TONE_DONE[]        = {{1047, 150}, {1319, 150}, {1568, 350}};
const Note TONE_END[]         = {{440, 200}, {0, 60}, {330, 400}};
const Note TONE_REJECT[]      = {{300, 200}};
const Note TONE_SET[]         = {{1800, 60}};

const Note* tonePlaying = nullptr;
int toneLen = 0, toneIdx = 0;
uint32_t toneNextAt = 0;

void playTone(const Note* notes, int len) {
  tonePlaying = notes; toneLen = len; toneIdx = 0; toneNextAt = 0;
}
void updateBuzzer(uint32_t now) {
  if (!tonePlaying || now < toneNextAt) return;
  if (toneIdx >= toneLen) { noTone(PIN_BUZZER); tonePlaying = nullptr; return; }
  const Note& n = tonePlaying[toneIdx++];
  if (n.freq) tone(PIN_BUZZER, n.freq); else noTone(PIN_BUZZER);
  toneNextAt = now + n.ms;
}
#define PLAY(arr) playTone(arr, sizeof(arr) / sizeof(arr[0]))

// ====================== 7. AKTUATOR BERBASIS PREDIKSI ML ======================
// Hardware fisik memakai level 0..200 natural (tanpa workaround simulator, aman untuk 5V 2A).
void fillRing(uint8_t r, uint8_t g, uint8_t b, int level) {
  if (level < 0) level = 0;
  if (level > 200) level = 200;
  uint32_t c = ring.Color((r * level) / 255, (g * level) / 255, (b * level) / 255);
  for (int i = 0; i < NUM_PIXELS; i++) ring.setPixelColor(i, c);
  ring.show();
}

void applyMlPrediction(MlFocusClass cls, float conf, const char* source, uint32_t now) {
  if (cls == ML_NONE) return;
  bool serverFresh = isServerMlFresh(mqtt.connected(), hasServerMl, now, lastServerMlMs, SERVER_ML_TIMEOUT_MS);
  if (!shouldAcceptMlPrediction(USE_EDGE_IMPULSE != 0, source, serverFresh)) return;
  bool sourceChanged = strcmp(activeMlSource, source) != 0;
  if (strcmp(source, "server") == 0) {
    hasServerMl = true;
    lastServerMlMs = now;
  }
  activeMlClass = cls;
  activeMlConfidence = conf;
  strncpy(activeMlSource, source, sizeof(activeMlSource) - 1);
  activeMlSource[sizeof(activeMlSource) - 1] = '\0';
  lastMlUpdateMs = now;

  if (cls != lastAnnouncedMlClass || sourceChanged) {
    bool classChanged = cls != lastAnnouncedMlClass;
    lastAnnouncedMlClass = cls;
    Serial.printf("[ML-%s] Prediksi -> %s (conf=%.2f)\n", activeMlSource, mlClassName(cls), conf);
    if (classChanged && core.inSession()) {
      switch (cls) {
        case ML_LOW_LIGHT_RISK: PLAY(TONE_LOW_LIGHT); break;
        case ML_DISTRACTED:     PLAY(TONE_DISTRACTED); break;
        case ML_AWAY:           PLAY(TONE_AWAY); break;
        default: break;
      }
    }
  }
}

void updateLamp(uint32_t now) {
  bool blinkFast = (now / 250) % 2 == 0;
  bool blinkSlow = (now / 600) % 2 == 0;
  brightness = brightnessFromLight(lightRaw, LDR_BRIGHT_IS_LOW);

  // Saat sesi fokus aktif dan prediksi ML segar (< 15 dtk), NeoPixel ditrigger oleh kelas prediksi ML
  bool mlActive = shouldMlDriveActuators(
      core.state, activeMlClass, now, lastMlUpdateMs, ML_FRESH_TIMEOUT_MS);
  if (mlActive) {
    switch (activeMlClass) {
      case ML_OPTIMAL_FOCUS:
        fillRing(255, 255, 255, 130);                         // Putih stabil nyaman
        return;
      case ML_LOW_LIGHT_RISK:
        fillRing(255, 210, 120, 200);                         // Kompensasi terang hangat maksimal
        return;
      case ML_DISTRACTED:
        fillRing(255, 175, 0, blinkFast ? 180 : 30);          // Kuning berkedip peringatan
        return;
      case ML_AWAY:
        fillRing(255, 40, 20, blinkSlow ? 100 : 20);          // Merah redup berkedip
        return;
      default: break;
    }
  }

  // Fallback status dasar saat belum ada prediksi ML masuk / saat RESULT
  if (core.inSession() && core.dockLifted) {
    fillRing(255, 0, 0, blinkFast ? 190 : 15);
    return;
  }
  switch (core.state) {
    case ST_IDLE:   fillRing(0, 0, 0, 0); break;
    case ST_READY:  fillRing(0, 80, 255, 45); break;
    case ST_FOCUS:  fillRing(255, 255, 255, brightness); break;
    case ST_AWAY:   fillRing(255, 160, 0, core.paused && !blinkSlow ? 20 : 120); break;
    case ST_RESULT:
      if (core.last.result == RES_SELESAI) fillRing(0, 255, 0, 150);
      else if (core.last.result == RES_END_PAKSA) fillRing(255, 0, 0, blinkFast ? 190 : 15);
      else fillRing(255, 0, 0, 45);
      break;
  }
}

void updateDockLed(uint32_t now) {
  bool on = (core.inSession() && core.dockLifted) ? ((now / 250) % 2 == 0) : dockOn;
  digitalWrite(PIN_LED_DOCK, on ? HIGH : LOW);
}

void updateNetLed(uint32_t now) {
  bool on;
  if (!USE_MQTT) on = false;
  else if (mqtt.connected()) on = true;
  else if (WiFi.status() == WL_CONNECTED) on = (now / 150) % 2;
  else on = (now / 500) % 2;
  digitalWrite(PIN_LED_NET, on ? HIGH : LOW);
}

// ====================== 8. OLED ======================
void updateOled(uint32_t now) {
  if (!oledOk) return;
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);

  display.setTextSize(1);
  display.setCursor(0, 0);
  display.print(core.stateName());
  if (outboxCount > 0) {
    display.setCursor(98, 0);
    display.print(outboxCount);
  }
  display.setCursor(116, 0);
  display.print(!USE_MQTT ? "-" : mqtt.connected() ? "M" : (WiFi.status() == WL_CONNECTED ? "w" : "-"));
  display.drawLine(0, 10, 127, 10, SSD1306_WHITE);

  uint32_t rem = core.remainingMs() / 1000;
  char buf[44];
  snprintf(buf, sizeof(buf), "%02lu:%02lu", (unsigned long)(rem / 60), (unsigned long)(rem % 60));
  display.setTextSize(3);
  display.setCursor(19, 15);
  display.print(buf);

  display.setTextSize(1);
  display.setCursor(0, 43);
  bool mlFresh = shouldMlDriveActuators(
      core.state, activeMlClass, now, lastMlUpdateMs, ML_FRESH_TIMEOUT_MS);
  if (mlFresh) {
    const char* shortLbl = "OPTIMAL";
    if (activeMlClass == ML_LOW_LIGHT_RISK) shortLbl = "CAHAYA KURANG";
    else if (activeMlClass == ML_DISTRACTED) shortLbl = "TERGANGGU";
    else if (activeMlClass == ML_AWAY) shortLbl = "DITINGGAL";
    snprintf(buf, sizeof(buf), "AI:%s %d%%", shortLbl, (int)(activeMlConfidence * 100));
    display.print(buf);
  } else if (core.rejectedRecently) {
    display.print("HP belum di dock!");
  } else if (core.inSession() && core.dockLifted) {
    snprintf(buf, sizeof(buf), "Kembalikan HP! %lus", (unsigned long)((core.dockLeftMs(now) + 999) / 1000));
    display.print(buf);
  } else {
    snprintf(buf, sizeof(buf), "Jrk:%dcm Std:%.1f", (int)distanceCm, distanceStd);
    display.print(buf);
  }

  display.setCursor(0, 55);
  snprintf(buf, sizeof(buf), "Cahaya:%d%% Dock:%s", lightPercent(lightRaw, LDR_BRIGHT_IS_LOW), dockOn ? "YA" : "NO");
  display.print(buf);
  display.display();
}

// ====================== 9. EDGE IMPULSE INFERENCE (CADANGAN OFFLINE) ======================
void runEdgeInferenceIfEnabled(uint32_t now) {
#if USE_EDGE_IMPULSE
  // Saat online & server Random Forest masih aktif merespons, Edge Impulse diam.
  // Begitu WiFi/MQTT putus atau server tidak membalas > 10 detik, Edge Impulse otomatis mengambil alih.
  if (!shouldRunEdgeFallback(true, mqtt.connected(), hasServerMl, now, lastServerMlMs, SERVER_ML_TIMEOUT_MS)) return;
  if (now - lastEdgeInfer < 1000) return;
  lastEdgeInfer = now;

  float features[5] = {
    distanceCm,
    distanceStd,
    distanceDelta,
    (float)lightPercent(lightRaw, LDR_BRIGHT_IS_LOW),
    dockOn ? 1.0f : 0.0f
  };
  signal_t signal;
  if (numpy::signal_from_buffer(features, 5, &signal) != 0) return;

  ei_impulse_result_t result = {0};
  if (run_classifier(&signal, &result, false) != EI_IMPULSE_OK) return;

  float bestVal = -1.0f;
  const char* bestLabel = nullptr;
  for (size_t ix = 0; ix < EI_CLASSIFIER_LABEL_COUNT; ix++) {
    if (result.classification[ix].value > bestVal) {
      bestVal = result.classification[ix].value;
      bestLabel = result.classification[ix].label;
    }
  }
  MlFocusClass cls = parseMlClass(bestLabel);
  if (cls != ML_NONE) applyMlPrediction(cls, bestVal, "edge", now);
#else
  (void)now;
#endif
}

// ====================== 10. MQTT & JSON ======================
unsigned long epochNow() {
  time_t t = time(nullptr);
  return t > 1700000000 ? (unsigned long)t : 0;
}

void publishMsg(const char* sub, const char* payload, bool retain) {
  if (!mqtt.connected()) return;
  char topic[80];
  snprintf(topic, sizeof(topic), "%s/%s", topicBase.c_str(), sub);
  mqtt.publish(topic, payload, retain);
}

void publishStatus() {
  char p[240];
  snprintf(p, sizeof(p),
           "{\"device\":\"%s\",\"ts\":%lu,\"state\":\"%s\",\"remaining_s\":%lu,\"target_s\":%lu,"
           "\"session_id\":\"%s\",\"ml_label\":\"%s\",\"ml_conf\":%.2f,\"demo\":%s}",
           deviceCode.c_str(), epochNow(), core.stateName(),
           (unsigned long)(core.remainingMs() / 1000),
           (unsigned long)((core.inSession() ? core.s.targetMs : core.p.sessionMs) / 1000),
           sessionId, mlClassName(activeMlClass), activeMlConfidence,
           demoMode ? "true" : "false");
  publishMsg("status", p, true);
}

void publishTelemetry() {
  char p[440];
  // Saat MQTT tersambung tetapi aktif terakhir masih "edge" (baru pulih dari offline),
  // kirim "edge_fallback" agar server kembali menjalankan Random Forest dan mengambil alih.
  const char* reportedSource = (mqtt.connected() && strcmp(activeMlSource, "edge") == 0)
                                   ? "edge_fallback"
                                   : activeMlSource;
  snprintf(p, sizeof(p),
           "{\"device\":\"%s\",\"ts\":%lu,\"state\":\"%s\",\"distance_cm\":%.1f,\"distance_std\":%.2f,"
           "\"distance_delta\":%.1f,\"threshold_cm\":%.1f,\"present\":%s,\"dock\":%s,\"light_raw\":%d,"
           "\"light_pct\":%d,\"brightness\":%d,\"elapsed_s\":%lu,\"remaining_s\":%lu,\"paused\":%s,"
           "\"ml_label\":\"%s\",\"ml_conf\":%.2f,\"ml_source\":\"%s\",\"demo\":%s}",
           deviceCode.c_str(), epochNow(), core.stateName(), distanceCm, distanceStd, distanceDelta,
           core.awayThreshold(), core.present() ? "true" : "false", dockOn ? "true" : "false",
           lightRaw, lightPercent(lightRaw, LDR_BRIGHT_IS_LOW), brightness,
           (unsigned long)((core.inSession() ? core.s.focusMs : 0) / 1000),
           (unsigned long)(core.remainingMs() / 1000), core.paused ? "true" : "false",
           mlClassName(activeMlClass), activeMlConfidence, reportedSource,
           demoMode ? "true" : "false");
  publishMsg("telemetry", p, false);
}

void publishEvent(EventType e) {
  char p[260];
  // Untuk AWAY_START dicatat sumber keputusannya: "ml" (prediksi model) atau "jarak" (aturan cadangan)
  const char* by = (e == EV_AWAY_START) ? (core.awayDecidedByMl ? "ml" : "jarak") : "-";
  snprintf(p, sizeof(p),
           "{\"device\":\"%s\",\"ts\":%lu,\"session_id\":\"%s\",\"type\":\"%s\",\"distance_cm\":%.1f,"
           "\"elapsed_s\":%lu,\"by\":\"%s\"}",
           deviceCode.c_str(), epochNow(), sessionId, FocusCore::eventName(e), distanceCm,
           (unsigned long)(core.s.focusMs / 1000), by);
  publishMsg("event", p, false);
}

void queueSession(const char* payload) {
  if (outboxCount == OUTBOX_MAX) {
    for (int i = 1; i < OUTBOX_MAX; i++) strcpy(outbox[i - 1], outbox[i]);
    outboxCount--;
  }
  char* slot = outbox[outboxCount];
  strncpy(slot, payload, sizeof(outbox[0]) - 16);
  slot[sizeof(outbox[0]) - 16] = '\0';
  size_t n = strlen(slot);
  if (n > 0 && slot[n - 1] == '}') strcpy(slot + n - 1, ",\"queued\":true}");
  outboxCount++;
  Serial.printf("[ANTREAN] Disimpan (%d menunggu)\n", outboxCount);
}

void flushOutbox() {
  char topic[80];
  snprintf(topic, sizeof(topic), "%s/session", topicBase.c_str());
  while (outboxCount > 0 && mqtt.connected()) {
    if (!mqtt.publish(topic, outbox[0], false)) break;
    for (int i = 1; i < outboxCount; i++) strcpy(outbox[i - 1], outbox[i]);
    outboxCount--;
    Serial.printf("[ANTREAN] 1 sesi terkirim, sisa %d\n", outboxCount);
  }
}

void publishSession() {
  const SessionSummary& s = core.last;
  char firstAway[16];
  if (s.firstAwayMs < 0) snprintf(firstAway, sizeof(firstAway), "null");
  else snprintf(firstAway, sizeof(firstAway), "%.2f", s.firstAwayMs / 60000.0f);
  char p[520];
  snprintf(p, sizeof(p),
           "{\"device\":\"%s\",\"session_id\":\"%s\",\"start_ts\":%lu,\"end_ts\":%lu,\"target_s\":%lu,"
           "\"focus_s\":%lu,\"completion_ratio\":%.3f,\"result\":\"%s\",\"end_reason\":\"%s\","
           "\"away_count\":%lu,\"away_total_s\":%lu,\"first_away_min\":%s,\"dock_lift_count\":%lu,"
           "\"away_by_ml\":%lu,\"avg_light_raw\":%lu,\"baseline_cm\":%.1f,\"demo\":%s}",
           deviceCode.c_str(), sessionId, sessionStartEpoch, epochNow(),
           (unsigned long)(s.targetMs / 1000), (unsigned long)(s.focusMs / 1000),
           s.targetMs ? (float)s.focusMs / s.targetMs : 0.0f,
           FocusCore::resultName(s.result), FocusCore::endReasonName(s.endReason),
           (unsigned long)s.awayCount, (unsigned long)(s.awayTotalMs / 1000), firstAway,
           (unsigned long)s.dockLiftCount, (unsigned long)s.awayByMlCount,
           (unsigned long)s.avgLight(), s.baselineCm,
           demoMode ? "true" : "false");
  char topic[80];
  snprintf(topic, sizeof(topic), "%s/session", topicBase.c_str());
  bool sent = (mqtt.connected() && outboxCount == 0) && mqtt.publish(topic, p, false);
  if (!sent) queueSession(p);
  Serial.print("[SESSION] ");
  Serial.println(p);
}

bool jsonFind(const String& js, const char* key, String& out) {
  String k = String("\"") + key + "\"";
  int i = js.indexOf(k);
  if (i < 0) return false;
  i = js.indexOf(':', i + k.length());
  if (i < 0) return false;
  i++;
  while (i < (int)js.length() && (js[i] == ' ' || js[i] == '"')) i++;
  int j = i;
  while (j < (int)js.length() && js[j] != ',' && js[j] != '}' && js[j] != '"') j++;
  out = js.substring(i, j);
  out.trim();
  return true;
}

void setDurationMin(float minutes, const char* source) {
  if (core.inSession()) { Serial.println("[TIMER] tidak bisa diubah saat sesi berjalan"); return; }
  if (minutes < 0.5f) minutes = 0.5f;
  if (minutes > 180.0f) minutes = 180.0f;
  core.p.sessionMs = (uint32_t)(minutes * 60000.0f);
  Serial.printf("[TIMER] durasi = %.1f mnt (%s)\n", minutes, source);
  PLAY(TONE_SET);
  publishStatus();
}

void cycleDuration() {
  uint32_t curMin = core.p.sessionMs / 60000;
  const int n = sizeof(DURATION_PRESETS) / sizeof(DURATION_PRESETS[0]);
  uint16_t next = DURATION_PRESETS[0];
  for (int i = 0; i < n; i++) {
    if (DURATION_PRESETS[i] > curMin) { next = DURATION_PRESETS[i]; break; }
  }
  setDurationMin(next, "tombol END");
}

void handleCommand(const String& js, const char* source) {
  String action, val;
  if (!jsonFind(js, "action", action)) return;
  if (action == "start") {
    pendingCmdStart = true;
    pendingCmdDurationMs = jsonFind(js, "duration_min", val) ? (uint32_t)(val.toFloat() * 60000.0f) : 0;
  } else if (action == "stop") {
    pendingCmdStop = true;
  } else if (action == "set_duration") {
    if (jsonFind(js, "duration_min", val)) setDurationMin(val.toFloat(), source);
  } else if (action == "set_mode") {
    if (!core.inSession() && jsonFind(js, "demo", val)) {
      demoMode = (val == "true");
      core.p = demoMode ? paramsDemo() : paramsNormal();
      publishStatus();
    }
  } else if (action == "apply_prediction") {
    String lbl, confStr;
    if (jsonFind(js, "label", lbl)) {
      float conf = jsonFind(js, "confidence", confStr) ? confStr.toFloat() : 1.0f;
      applyMlPrediction(parseMlClass(lbl.c_str()), conf, "server", millis());
    }
  }
}

void onMqttMessage(char* topic, byte* payload, unsigned int len) {
  String js;
  for (unsigned int i = 0; i < len; i++) js += (char)payload[i];
  Serial.printf("[CMD] %s %s\n", topic, js.c_str());
  handleCommand(js, "MQTT");
}

// ====================== 11. SERIAL MONITOR & MODE REKAM DATASET ======================
String serialLine;
uint32_t serialLastChar = 0;

void processSerialLine() {
  String line = serialLine;
  serialLine = "";
  line.trim();
  if (line.length() == 0) return;
  if (line[0] == '{') { handleCommand(line, "Serial"); return; }
  String low = line;
  low.toLowerCase();
  if (low == "csv on") {
    csvStreamMode = true;
    Serial.println("[CSV] Stream aktif -> CSV_DATA,distance_cm,distance_std,distance_delta,light_raw,light_pct,dock");
  } else if (low == "sensor on" || low == "sensor off") {
    sensorMonitor = (low == "sensor on");
    Serial.printf("[SENSOR] Tampilan data sensor %s\n", sensorMonitor ? "AKTIF (tiap 1 detik)" : "nonaktif");
  } else if (low == "csv off") {
    csvStreamMode = false;
    Serial.println("[CSV] Stream nonaktif");
  } else if (low == "baseline" || low == "base") {
    idleBaselineCm = clampBaselineCm(distanceCm);
    Serial.printf("[CSV] Baseline jarak dikalibrasi = %.1f cm\n", idleBaselineCm);
  } else if (low == "start") handleCommand("{\"action\":\"start\"}", "Serial");
  else if (low == "stop") handleCommand("{\"action\":\"stop\"}", "Serial");
  else if (low == "demo") handleCommand("{\"action\":\"set_mode\",\"demo\":true}", "Serial");
  else if (low == "normal") handleCommand("{\"action\":\"set_mode\",\"demo\":false}", "Serial");
  else if (low.startsWith("wifi ")) {
    // Format: wifi SSID|PASSWORD (tersimpan permanen di NVS ESP32)
    int sep = line.indexOf('|', 5);
    if (sep > 5) {
      wifiSsid = line.substring(5, sep);
      wifiPass = line.substring(sep + 1);
      prefs.begin("focuslamp", false);
      prefs.putString("ssid", wifiSsid);
      prefs.putString("pass", wifiPass);
      prefs.end();
      Serial.printf("[NVS] WiFi disimpan (%s), menyambung ulang...\n", wifiSsid.c_str());
      WiFi.begin(wifiSsid.c_str(), wifiPass.c_str());
    }
  } else if (line.toFloat() > 0) setDurationMin(line.toFloat(), "Serial");
  else Serial.println("[HELP] Perintah: sensor on | sensor off | csv on | csv off | baseline | start | stop | demo | normal | wifi SSID|PASS | <menit>");
}

void readSerialCommands(uint32_t now) {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    serialLastChar = now;
    if (c == '\n' || c == '\r') processSerialLine();
    else if (serialLine.length() < 160) serialLine += c;
  }
  if (serialLine.length() > 0 && now - serialLastChar > 300) processSerialLine();
}

void maintainNetwork(uint32_t now) {
  if (!USE_MQTT) return;
  bool wifiUp = WiFi.status() == WL_CONNECTED;
  if (wifiUp && !wifiWasConnected) {
    Serial.printf("[WIFI] Tersambung, IP %s\n", WiFi.localIP().toString().c_str());
    configTime(0, 0, "pool.ntp.org", "time.google.com");
  }
  wifiWasConnected = wifiUp;
  if (!timeSynced && epochNow() > 0) timeSynced = true;
  if (mqttWasConnected && !mqtt.connected()) mqttWasConnected = false;
  if (!wifiUp) {
    if (now - lastWifiRetry >= 10000) { lastWifiRetry = now; WiFi.reconnect(); }
    return;
  }
  if (!mqtt.connected()) {
    if (now - lastMqttAttempt < 5000 && lastMqttAttempt != 0) return;
    lastMqttAttempt = now;
    char clientId[40];
    snprintf(clientId, sizeof(clientId), "focuslamp-%s-%04X", deviceCode.c_str(), (unsigned)random(0x10000));
    if (mqtt.connect(clientId, MQTT_DEVICE_USER, MQTT_DEVICE_PASS)) {
      mqttWasConnected = true;
      Serial.println("[MQTT] Tersambung");
      char cmdTopic[80];
      snprintf(cmdTopic, sizeof(cmdTopic), "%s/cmd", topicBase.c_str());
      mqtt.subscribe(cmdTopic, 1);
      publishStatus();
      flushOutbox();
    }
  } else {
    mqtt.loop();
    if (outboxCount > 0 && now - lastFlush >= 5000) { lastFlush = now; flushOutbox(); }
  }
}

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\n=== FocusLamp Stage 3 (ESP32 Fisik + AI) ===");
  Serial.println("[INFO] Data sensor tampil tiap 1 detik (baris [SENSOR]). Ketik `sensor off` untuk berhenti, `help` untuk perintah lain.");

  prefs.begin("focuslamp", true);
  wifiSsid = prefs.getString("ssid", DEFAULT_WIFI_SSID);
  wifiPass = prefs.getString("pass", DEFAULT_WIFI_PASS);
  prefs.end();
  topicBase = String("sic8/focuslamp/") + deviceCode;

  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_DOCK, INPUT_PULLUP);
  pinMode(PIN_BTN_START, INPUT_PULLUP);
  pinMode(PIN_BTN_END, INPUT_PULLUP);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_LED_DOCK, OUTPUT);
  pinMode(PIN_LED_NET, OUTPUT);

  // Self-test indikator LED 0,5 detik saat dinyalakan
  digitalWrite(PIN_LED_DOCK, HIGH);
  digitalWrite(PIN_LED_NET, HIGH);
  delay(500);
  digitalWrite(PIN_LED_DOCK, LOW);
  digitalWrite(PIN_LED_NET, LOW);

  analogReadResolution(12);
  attachInterrupt(digitalPinToInterrupt(PIN_BTN_START), onStartIsr, FALLING);
  attachInterrupt(digitalPinToInterrupt(PIN_BTN_END), onEndIsr, FALLING);

  ring.begin();
  ring.clear();
  ring.show();

  oledOk = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  if (oledOk) {
    display.clearDisplay();
    display.setTextColor(SSD1306_WHITE);
    display.setTextSize(2);
    display.setCursor(4, 24);
    display.print("FocusLamp");
    display.display();
  }

  core.begin(demoMode ? paramsDemo() : paramsNormal(), millis());

  if (USE_MQTT) {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(wifiSsid.c_str(), wifiPass.c_str());
    if (USE_EMQX_ROOT_CA) tlsClient.setCACert(EMQX_ROOT_CA);
    else tlsClient.setInsecure();
    mqtt.setServer(MQTT_BROKER_HOST, MQTT_BROKER_PORT);
    mqtt.setCallback(onMqttMessage);
    mqtt.setBufferSize(768);
    mqtt.setKeepAlive(30);
  }
}

void loop() {
  uint32_t now = millis();
  maintainNetwork(now);
  now = millis();
  readSerialCommands(now);

  readDock(now);
  if (lightFiltered < 0 || now - lastLightSampleMs >= LIGHT_SAMPLE_MS) {
    lastLightSampleMs = now;
    int sample = analogRead(PIN_LDR);
    lightFiltered = (lightFiltered < 0) ? sample : lightFiltered + LIGHT_SMOOTHING * (sample - lightFiltered);
    lightRaw = (int)(lightFiltered + 0.5f);
  }
  brightness = brightnessFromLight(lightRaw, LDR_BRIGHT_IS_LOW);

  if (now - lastDistRead >= 200) {
    lastDistRead = now;
    float rawCm = readUltrasonicCm();
    lastRawCm = rawCm;
    distBuf[distIdx] = rawCm;
    distIdx = (distIdx + 1) % 5;
    distanceCm = median5(distBuf);

    distWin[distWinIdx] = distanceCm;
    distWinIdx = (distWinIdx + 1) % 10;
    distanceStd = computeStd10(distWin);
    float base = core.inSession() ? core.s.baselineCm : idleBaselineCm;
    distanceDelta = distanceCm - base;
  }

  // Stream CSV tiap 2 detik untuk perekaman dataset real (ml/collect_dataset.py).
  // 2 detik = panjang jendela distance_std (10 bacaan x 200 ms), sehingga tiap baris
  // memakai bacaan sensor yang berbeda dan tidak "kembar" dengan baris sebelumnya.
  if (csvStreamMode && now - lastCsvLog >= CSV_INTERVAL_MS) {
    lastCsvLog = now;
    Serial.printf("CSV_DATA,%.2f,%.2f,%.2f,%d,%d,%d\n",
                  distanceCm, distanceStd, distanceDelta, lightRaw,
                  lightPercent(lightRaw, LDR_BRIGHT_IS_LOW), dockOn ? 1 : 0);
  }

  // Semua data sensor dalam satu baris tiap 1 detik, untuk kalibrasi di Serial Monitor.
  // Nama & satuan kolom sama dengan dataset (distance_cm, distance_std, distance_delta, light_raw, light_pct, dock).
  if (sensorMonitor && now - lastSensorLog >= SENSOR_LOG_MS) {
    lastSensorLog = now;
    float base = core.inSession() ? core.s.baselineCm : idleBaselineCm;
    Serial.printf("[SENSOR] distance_cm=%.1f (mentah %.1f) distance_std=%.2f distance_delta=%.1f baseline=%.1f | "
                  "light_raw=%d light_pct=%d brightness=%d | dock=%d | START=%s END=%s | status=%s | AI=%s %.0f%%\n",
                  distanceCm, lastRawCm, distanceStd, distanceDelta, base,
                  lightRaw, lightPercent(lightRaw, LDR_BRIGHT_IS_LOW), brightness,
                  dockOn ? 1 : 0,
                  digitalRead(PIN_BTN_START) == LOW ? "ditekan" : "lepas",
                  digitalRead(PIN_BTN_END) == LOW ? "ditekan" : "lepas",
                  core.stateName(), mlClassName(activeMlClass), activeMlConfidence * 100.0f);
  }

  // Inferensi lokal Edge Impulse bila diaktifkan
  runEdgeInferenceIfEnabled(now);

  FocusInputs in;
  in.dock = dockOn;
  in.distanceCm = distanceCm;
  in.lightRaw = lightRaw;
  noInterrupts();
  in.startPressed = startFlag; startFlag = false;
  in.endPressed = endFlag; endFlag = false;
  interrupts();
  in.cmdStart = pendingCmdStart; in.cmdDurationMs = pendingCmdDurationMs;
  in.cmdStop = pendingCmdStop;
  // Jeda timer (status AWAY) diputuskan oleh prediksi ML bila prediksi masih segar (< 15 dtk).
  // Bila MQTT/model tidak tersedia, FocusCore memakai aturan jarak sebagai cadangan.
  in.mlAway = mlAwayFlag(now - lastMlUpdateMs <= ML_FRESH_TIMEOUT_MS, activeMlClass);
  pendingCmdStart = pendingCmdStop = false; pendingCmdDurationMs = 0;

  if (in.endPressed && core.state == ST_READY) { in.endPressed = false; cycleDuration(); }

  core.update(now, in);

  EventType e;
  while (core.popEvent(e)) {
    if (e == EV_SESSION_START) {
      activeMlClass = ML_NONE;
      lastAnnouncedMlClass = ML_NONE;
      activeMlConfidence = 0.0f;
      sessionStartEpoch = epochNow();
      snprintf(sessionId, sizeof(sessionId), "%s-%lu", deviceCode.c_str(),
               sessionStartEpoch ? sessionStartEpoch : (unsigned long)(now / 1000));
    }
    publishEvent(e);
    switch (e) {
      case EV_SESSION_START:  PLAY(TONE_START); break;
      case EV_AWAY_START:     PLAY(TONE_AWAY); break;
      case EV_DOCK_LIFTED:    PLAY(TONE_DOCK); break;
      case EV_START_REJECTED: PLAY(TONE_REJECT); break;
      case EV_SESSION_END:
        activeMlClass = ML_NONE;
        lastAnnouncedMlClass = ML_NONE;
        activeMlConfidence = 0.0f;
        if (core.last.result == RES_SELESAI) PLAY(TONE_DONE); else PLAY(TONE_END);
        publishSession();
        break;
      default: break;
    }
  }

  if (core.state != lastState || core.paused != lastPaused || core.dockLifted != lastLifted) {
    lastState = core.state; lastPaused = core.paused; lastLifted = core.dockLifted;
    publishStatus();
  }

  uint32_t interval = demoMode ? 2000 : 3000;
  if (now - lastTelemetry >= interval) {
    lastTelemetry = now;
    publishTelemetry();
  }

  if (now - lastLamp >= 50) { lastLamp = now; updateLamp(now); }
  updateDockLed(now);
  updateNetLed(now);
  if (now - lastOled >= 250) { lastOled = now; updateOled(now); }
  updateBuzzer(now);
  delay(5);
}
