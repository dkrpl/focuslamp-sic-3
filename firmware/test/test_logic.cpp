// =====================================================================
//  test_logic.cpp - Uji otomatis logika focus_logic.h di komputer
//  Compile & jalankan:
//    g++ -std=c++11 -o test_logic firmware/test/test_logic.cpp && ./test_logic
// =====================================================================
#include "../focuslamp_esp32/focus_logic.h"
#include <cstdio>
#include <vector>
#include <string>

static int fails = 0, passes = 0;
#define CHECK(cond, msg) do { if (cond) { passes++; } else { fails++; printf("   FAIL: %s  (line %d)\n", msg, __LINE__); } } while (0)

struct Sim {
  FocusCore c; uint32_t t = 0; FocusInputs in; std::vector<std::string> ev;
  Sim() { c.begin(paramsDemo(), 0); in.distanceCm = 50; in.lightRaw = 2000; }
  void tick(uint32_t ms = 100) {
    t += ms; c.update(t, in);
    in.startPressed = in.endPressed = in.cmdStart = in.cmdStop = false; in.cmdDurationMs = 0;
    EventType e; while (c.popEvent(e)) ev.push_back(FocusCore::eventName(e));
  }
  void run(uint32_t ms) { for (uint32_t x = 0; x < ms; x += 100) tick(); }
  bool has(const char* name) { for (auto& s : ev) if (s == name) return true; return false; }
  int count(const char* name) { int n = 0; for (auto& s : ev) if (s == name) n++; return n; }
  void dockAndStart() { in.dock = true; tick(); in.startPressed = true; tick(); }
};

int main() {
  printf("TC-01 mulai tanpa HP di dock\n");
  { Sim s; s.in.dock = false; s.tick(); s.in.startPressed = true; s.tick();
    CHECK(s.c.state == ST_IDLE, "tetap IDLE"); CHECK(s.has("START_REJECTED"), "event START_REJECTED");
    CHECK(!s.has("SESSION_START"), "sesi tidak mulai"); CHECK(s.c.rejectedRecently, "pesan OLED aktif"); }

  printf("TC-03 mulai sesi normal\n");
  { Sim s; s.dockAndStart();
    CHECK(s.c.state == ST_FOCUS, "masuk FOCUS"); CHECK(s.has("SESSION_START"), "event SESSION_START");
    CHECK(s.c.s.baselineCm == 50, "baseline = 50 cm"); s.run(1000);
    CHECK(s.c.remainingMs() <= 119000 && s.c.remainingMs() >= 118000, "countdown berjalan"); }

  printf("TC-04 pergi lalu kembali\n");
  { Sim s; s.dockAndStart(); s.run(3000);
    s.in.distanceCm = 150; s.run(4800); CHECK(s.c.state == ST_FOCUS, "belum AWAY sebelum 5 dtk");
    s.run(400); CHECK(s.c.state == ST_AWAY, "AWAY setelah >= 5 dtk"); CHECK(s.has("AWAY_START"), "event AWAY_START");
    s.in.distanceCm = 50; s.run(1800); CHECK(s.c.state == ST_AWAY, "belum kembali sebelum 2 dtk");
    s.run(400); CHECK(s.c.state == ST_FOCUS, "FOCUS lagi"); CHECK(s.has("AWAY_END"), "event AWAY_END");
    CHECK(s.c.s.awayCount == 1, "away_count = 1");
    CHECK(s.c.s.awayTotalMs >= 5000 && s.c.s.awayTotalMs <= 5400, "away_total ~5,2 dtk");
    CHECK(s.c.s.firstAwayMs >= 7000 && s.c.s.firstAwayMs <= 9000, "first_away tercatat"); }

  printf("TC-05 noise jarak 2 dtk\n");
  { Sim s; s.dockAndStart(); s.run(2000); s.in.distanceCm = 150; s.run(2000); s.in.distanceCm = 50; s.run(6000);
    CHECK(s.c.state == ST_FOCUS, "tetap FOCUS"); CHECK(!s.has("AWAY_START"), "tidak ada AWAY_START");
    CHECK(s.c.s.awayCount == 0, "away_count = 0"); }

  printf("TC-06 sesi ditinggal\n");
  { Sim s; s.dockAndStart(); s.run(2000); s.in.distanceCm = 150;
    s.run(5100); CHECK(s.c.state == ST_AWAY, "AWAY");
    s.run(5000); CHECK(s.c.paused, "timer dijeda setelah 10 dtk sejak pergi"); CHECK(s.has("TIMER_PAUSE"), "event TIMER_PAUSE");
    uint32_t f1 = s.c.s.focusMs; s.run(3000); CHECK(s.c.s.focusMs == f1, "waktu fokus berhenti saat dijeda");
    s.run(8000); CHECK(s.c.state == ST_RESULT, "berakhir"); CHECK(s.c.last.result == RES_DITINGGAL, "hasil DITINGGAL");
    CHECK(s.c.last.awayTotalMs >= 19500 && s.c.last.awayTotalMs <= 20500, "away_total ~20 dtk"); }

  printf("TC-07 HP diangkat sebentar\n");
  { Sim s; s.dockAndStart(); s.run(2000); s.in.dock = false; s.tick();
    CHECK(s.c.dockLifted, "status HP diangkat"); CHECK(s.has("DOCK_LIFTED"), "event DOCK_LIFTED");
    uint32_t f1 = s.c.s.focusMs; s.run(3000); CHECK(s.c.s.focusMs == f1, "timer berhenti saat HP diangkat");
    s.in.dock = true; s.tick(); CHECK(s.c.state == ST_FOCUS, "lanjut FOCUS"); CHECK(s.has("DOCK_RETURNED"), "event DOCK_RETURNED");
    CHECK(s.c.s.dockLiftCount == 1, "dock_lift_count = 1"); }

  printf("TC-08 HP diangkat terlalu lama\n");
  { Sim s; s.dockAndStart(); s.run(2000); s.in.dock = false; s.run(5200);
    CHECK(s.c.state == ST_RESULT, "berakhir"); CHECK(s.c.last.result == RES_END_PAKSA, "hasil END_PAKSA");
    CHECK(s.c.last.endReason == END_DOCK, "alasan hp_diangkat"); }

  printf("TC-09 end paksa via tombol\n");
  { Sim s; s.dockAndStart(); s.run(10000); s.in.endPressed = true; s.tick();
    CHECK(s.c.last.result == RES_END_PAKSA, "hasil END_PAKSA"); CHECK(s.c.last.endReason == END_BUTTON, "alasan tombol_end");
    CHECK(s.c.last.focusMs < s.c.last.targetMs, "focus_s < target_s");
    s.run(5100); CHECK(s.c.state == ST_READY, "kembali READY setelah 5 dtk"); }

  printf("TC-10 sesi selesai\n");
  { Sim s; s.dockAndStart(); s.run(120500);
    CHECK(s.c.last.result == RES_SELESAI, "hasil SELESAI"); CHECK(s.c.last.focusMs == s.c.last.targetMs, "completion_ratio = 1");
    CHECK(s.count("SESSION_END") == 1, "tepat satu SESSION_END"); }

  printf("TC-11 cahaya ruangan -> kecerahan\n");
  { int terang = brightnessFromLight(300, true), gelap = brightnessFromLight(3900, true);
    CHECK(gelap > terang, "ruangan gelap -> lampu lebih terang");
    CHECK(terang >= 60 && gelap <= 200, "dalam batas 60..200");
    CHECK(lightPercent(300, true) > lightPercent(3900, true), "persen cahaya konsisten"); }

  printf("TC-12 perintah start dari dashboard (3 menit)\n");
  { Sim s; s.in.dock = true; s.tick(); s.in.cmdStart = true; s.in.cmdDurationMs = 180000; s.tick();
    CHECK(s.c.state == ST_FOCUS, "sesi mulai"); CHECK(s.c.s.targetMs == 180000, "durasi 3 menit");
    s.in.cmdStop = true; s.tick(); CHECK(s.c.last.endReason == END_DASHBOARD, "stop dari dashboard tercatat"); }

  printf("Stage 3: parseMlClass & mlClassName (4 kelas)\n");
  { CHECK(parseMlClass("OPTIMAL_FOCUS") == ML_OPTIMAL_FOCUS, "parse OPTIMAL_FOCUS");
    CHECK(parseMlClass("LOW_LIGHT_RISK") == ML_LOW_LIGHT_RISK, "parse LOW_LIGHT_RISK");
    CHECK(parseMlClass("DISTRACTED") == ML_DISTRACTED, "parse DISTRACTED");
    CHECK(parseMlClass("AWAY") == ML_AWAY, "parse AWAY");
    CHECK(strcmp(mlClassName(ML_DISTRACTED), "DISTRACTED") == 0, "name DISTRACTED"); }

  printf("Stage 3: mode hibrida (online Random Forest server, offline cadangan Edge Impulse) & guard aktuator\n");
  { CHECK(isServerMlFresh(true, true, 5000, 2000, 10000), "MQTT aktif + prediksi server 3 dtk lalu -> server segar");
    CHECK(!isServerMlFresh(false, true, 5000, 2000, 10000), "MQTT putus -> server tidak segar");
    CHECK(!isServerMlFresh(true, false, 5000, 0, 10000), "belum pernah ada prediksi server -> tidak segar");
    CHECK(!isServerMlFresh(true, true, 15000, 2000, 10000), "server diam >10 dtk -> timeout");

    CHECK(!shouldRunEdgeFallback(false, false, false, 5000, 0, 10000), "USE_EDGE_IMPULSE=0 -> edge tidak pernah jalan");
    CHECK(!shouldRunEdgeFallback(true, true, true, 5000, 2000, 10000), "online & server segar -> edge diam (pakai Random Forest)");
    CHECK(shouldRunEdgeFallback(true, false, true, 5000, 2000, 10000), "MQTT putus -> edge otomatis aktif");
    CHECK(shouldRunEdgeFallback(true, true, true, 15000, 2000, 10000), "server timeout >10 dtk -> edge otomatis aktif");
    CHECK(shouldRunEdgeFallback(true, true, false, 5000, 0, 10000), "baru menyala / server belum membalas -> edge siap bantu");

    CHECK(shouldAcceptMlPrediction(true, "server", true), "online: terima prediksi Random Forest server");
    CHECK(shouldAcceptMlPrediction(true, "server", false), "baru reconnect dari offline: server langsung ambil alih");
    CHECK(!shouldAcceptMlPrediction(true, "edge", true), "online & server segar: tolak overwrite edge");
    CHECK(shouldAcceptMlPrediction(true, "edge", false), "offline / server timeout: terima cadangan edge");
    CHECK(!shouldAcceptMlPrediction(false, "edge", false), "edge nonaktif: tolak source edge");
    CHECK(shouldAcceptMlPrediction(false, "server", false), "edge nonaktif: terima source server");
    CHECK(!shouldAcceptMlPrediction(false, nullptr, false), "tolak source null");
    CHECK(!shouldAcceptMlPrediction(false, "", false), "tolak source kosong");

    CHECK(!shouldMlDriveActuators(ST_IDLE, ML_AWAY, 1000, 900, 15000), "IDLE tidak boleh dibajak ML");
    CHECK(!shouldMlDriveActuators(ST_READY, ML_DISTRACTED, 1000, 900, 15000), "READY tidak boleh dibajak ML");
    CHECK(!shouldMlDriveActuators(ST_RESULT, ML_OPTIMAL_FOCUS, 1000, 900, 15000), "RESULT tidak boleh dibajak ML");
    CHECK(shouldMlDriveActuators(ST_FOCUS, ML_LOW_LIGHT_RISK, 1000, 900, 15000), "FOCUS aktif + segar -> ML kontrol aktuator");
    CHECK(shouldMlDriveActuators(ST_AWAY, ML_AWAY, 1000, 900, 15000), "AWAY aktif + segar -> ML kontrol aktuator");
    CHECK(!shouldMlDriveActuators(ST_FOCUS, ML_OPTIMAL_FOCUS, 20000, 1000, 15000), "prediksi basi (>15 dtk) nonaktif");
    CHECK(!shouldMlDriveActuators(ST_FOCUS, ML_NONE, 1000, 900, 15000), "ML_NONE nonaktif");

    CHECK(clampBaselineCm(10.0f) == 20.0f, "baseline min clamp 20 cm");
    CHECK(clampBaselineCm(65.0f) == 65.0f, "baseline normal tetap");
    CHECK(clampBaselineCm(200.0f) == 150.0f, "baseline max clamp 150 cm"); }

  printf("Stage 3: jeda timer diputuskan prediksi ML (aturan jarak hanya cadangan)\n");
  { CHECK(mlAwayFlag(false, ML_AWAY) == -1, "prediksi basi -> cadangan jarak");
    CHECK(mlAwayFlag(true, ML_NONE) == -1, "belum ada prediksi -> cadangan jarak");
    CHECK(mlAwayFlag(true, ML_AWAY) == 1, "ML AWAY -> pergi");
    CHECK(mlAwayFlag(true, ML_DISTRACTED) == 0, "ML DISTRACTED -> masih di meja");
    CHECK(decideAway(1, 50, 50, 40), "ML AWAY menang walau jarak dekat");
    CHECK(!decideAway(0, 150, 50, 40), "ML hadir menang walau jarak jauh");
    CHECK(decideAway(-1, 150, 50, 40), "tanpa ML: jarak jauh -> pergi");
    CHECK(!decideAway(-1, 60, 50, 40), "tanpa ML: jarak dekat -> hadir"); }

  printf("Stage 3: sesi dengan prediksi ML AWAY -> AWAY lalu timer dijeda\n");
  { Sim s; s.dockAndStart(); s.run(2000);
    s.in.mlAway = 1; s.in.distanceCm = 50;            // model bilang AWAY, jarak tetap dekat
    s.run(5100); CHECK(s.c.state == ST_AWAY, "AWAY karena prediksi ML");
    CHECK(s.c.awayDecidedByMl, "sumber keputusan tercatat = ML");
    CHECK(s.c.s.awayByMlCount == 1, "away_by_ml = 1");
    s.run(5000); CHECK(s.c.paused, "timer dijeda oleh keputusan ML");
    s.in.mlAway = 0; s.run(2100); CHECK(s.c.state == ST_FOCUS, "ML hadir lagi -> FOCUS"); }

  printf("Stage 3: tanpa prediksi ML (offline) -> aturan jarak tetap jalan\n");
  { Sim s; s.dockAndStart(); s.run(2000);
    s.in.mlAway = -1; s.in.distanceCm = 150;
    s.run(5100); CHECK(s.c.state == ST_AWAY, "AWAY dari aturan jarak cadangan");
    CHECK(!s.c.awayDecidedByMl, "sumber keputusan = jarak");
    CHECK(s.c.s.awayByMlCount == 0, "away_by_ml = 0"); }

  printf("\n%d checks passed, %d failed\n", passes, fails);
  return fails ? 1 : 0;
}
