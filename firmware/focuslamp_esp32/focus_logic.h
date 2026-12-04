// =====================================================================
//  focus_logic.h  -  Logika inti FocusLamp (state machine + kelas ML Stage 3)
// ---------------------------------------------------------------------
//  File ini sengaja bebas dari library Arduino agar dapat diuji langsung
//  di komputer lewat firmware/test/test_logic.cpp.
// =====================================================================
#pragma once
#include <stdint.h>
#include <string.h>

enum FocusState : uint8_t { ST_IDLE, ST_READY, ST_FOCUS, ST_AWAY, ST_RESULT };
enum SessionResult : uint8_t { RES_NONE, RES_SELESAI, RES_END_PAKSA, RES_DITINGGAL };
enum EndReason : uint8_t { END_NONE, END_TIMEOUT, END_BUTTON, END_DOCK, END_DASHBOARD, END_AWAY };
enum EventType : uint8_t {
  EV_NONE, EV_SESSION_START, EV_AWAY_START, EV_AWAY_END, EV_TIMER_PAUSE,
  EV_DOCK_LIFTED, EV_DOCK_RETURNED, EV_SESSION_END, EV_START_REJECTED,
  EV_ML_PREDICTION
};

// 4 kelas prediksi Machine Learning Stage 3 (real-time dari sensor fisik)
enum MlFocusClass : uint8_t {
  ML_NONE = 0,
  ML_OPTIMAL_FOCUS = 1,
  ML_LOW_LIGHT_RISK = 2,
  ML_DISTRACTED = 3,
  ML_AWAY = 4
};

inline const char* mlClassName(MlFocusClass c) {
  switch (c) {
    case ML_OPTIMAL_FOCUS:  return "OPTIMAL_FOCUS";
    case ML_LOW_LIGHT_RISK: return "LOW_LIGHT_RISK";
    case ML_DISTRACTED:     return "DISTRACTED";
    case ML_AWAY:           return "AWAY";
    default:                return "NONE";
  }
}

inline MlFocusClass parseMlClass(const char* name) {
  if (!name) return ML_NONE;
  if (strcmp(name, "OPTIMAL_FOCUS") == 0)  return ML_OPTIMAL_FOCUS;
  if (strcmp(name, "LOW_LIGHT_RISK") == 0) return ML_LOW_LIGHT_RISK;
  if (strcmp(name, "DISTRACTED") == 0)     return ML_DISTRACTED;
  if (strcmp(name, "AWAY") == 0)           return ML_AWAY;
  return ML_NONE;
}

// Cek apakah prediksi Random Forest dari server masih segar (MQTT tersambung & baru diterima).
inline bool isServerMlFresh(
    bool mqttConnected,
    bool hasServerMl,
    uint32_t now,
    uint32_t lastServerMlMs,
    uint32_t serverTimeoutMs) {
  if (!mqttConnected || !hasServerMl) return false;
  return (uint32_t)(now - lastServerMlMs) <= serverTimeoutMs;
}

// Kapan Edge Impulse on-device diaktifkan sebagai cadangan offline:
// aktif bila USE_EDGE_IMPULSE=1 DAN prediksi server tidak tersedia (MQTT putus / server timeout).
inline bool shouldRunEdgeFallback(
    bool useEdgeImpulse,
    bool mqttConnected,
    bool hasServerMl,
    uint32_t now,
    uint32_t lastServerMlMs,
    uint32_t serverTimeoutMs) {
  if (!useEdgeImpulse) return false;
  return !isServerMlFresh(mqttConnected, hasServerMl, now, lastServerMlMs, serverTimeoutMs);
}

// Prioritas hibrida:
// - Online: "server" (Random Forest Colab) selalu diterima sebagai model utama.
// - Offline / server timeout: "edge" (Edge Impulse di ESP32) diterima sebagai cadangan (!serverFresh).
inline bool shouldAcceptMlPrediction(bool useEdgeImpulse, const char* source, bool serverFresh = false) {
  if (!source || source[0] == '\0') return false;
  if (strcmp(source, "server") == 0) return true;
  if (strcmp(source, "edge") == 0) return useEdgeImpulse && !serverFresh;
  return false;
}

inline bool shouldMlDriveActuators(
    FocusState state,
    MlFocusClass cls,
    uint32_t now,
    uint32_t lastMlUpdateMs,
    uint32_t timeoutMs) {
  if (state != ST_FOCUS && state != ST_AWAY) return false;
  if (cls == ML_NONE) return false;
  return (uint32_t)(now - lastMlUpdateMs) <= timeoutMs;
}

// Keputusan "pengguna pergi" untuk timer sesi.
// mlAway: -1 = tidak ada prediksi ML segar (pakai aturan jarak cadangan),
//          0 = model memprediksi pengguna ada di meja, 1 = model memprediksi AWAY.
// Saat prediksi ML segar tersedia, MODEL yang menentukan jeda timer;
// aturan jarak hanya dipakai sebagai cadangan saat koneksi/model tidak tersedia.
inline bool decideAway(int8_t mlAway, float distanceCm, float baselineCm, float awayDeltaCm) {
  if (mlAway >= 0) return mlAway == 1;
  return distanceCm > baselineCm + awayDeltaCm;
}

inline int8_t mlAwayFlag(bool mlFresh, MlFocusClass cls) {
  if (!mlFresh || cls == ML_NONE) return -1;
  return cls == ML_AWAY ? 1 : 0;
}

inline float clampBaselineCm(float distanceCm) {
  if (distanceCm < 20.0f) return 20.0f;
  if (distanceCm > 150.0f) return 150.0f;
  return distanceCm;
}

struct FocusParams {
  uint32_t sessionMs;
  uint32_t confirmAwayMs;
  uint32_t confirmBackMs;
  uint32_t pauseAfterMs;
  uint32_t abandonAfterMs;
  uint32_t dockToleranceMs;
  uint32_t resultHoldMs;
  float awayDeltaCm;
};

inline FocusParams paramsNormal() {
  FocusParams p;
  p.sessionMs = 25UL * 60UL * 1000UL;
  p.confirmAwayMs = 30000; p.confirmBackMs = 5000;
  p.pauseAfterMs = 120000; p.abandonAfterMs = 300000;
  p.dockToleranceMs = 10000; p.resultHoldMs = 5000;
  p.awayDeltaCm = 40.0f;
  return p;
}

inline FocusParams paramsDemo() {
  FocusParams p;
  p.sessionMs = 2UL * 60UL * 1000UL;
  p.confirmAwayMs = 5000; p.confirmBackMs = 2000;
  p.pauseAfterMs = 10000; p.abandonAfterMs = 20000;
  p.dockToleranceMs = 5000; p.resultHoldMs = 5000;
  p.awayDeltaCm = 40.0f;
  return p;
}

struct FocusInputs {
  bool dock = false;
  float distanceCm = 400.0f;
  int lightRaw = 0;
  bool startPressed = false;
  bool endPressed = false;
  bool cmdStart = false;
  uint32_t cmdDurationMs = 0;
  bool cmdStop = false;
  int8_t mlAway = -1;   // lihat decideAway(): -1 cadangan jarak, 0/1 dari prediksi ML
};

struct SessionSummary {
  uint32_t startMs = 0, endMs = 0;
  uint32_t targetMs = 0, focusMs = 0;
  uint32_t awayCount = 0, awayTotalMs = 0;
  int32_t firstAwayMs = -1;
  uint32_t dockLiftCount = 0;
  uint32_t awayByMlCount = 0;   // berapa kali status AWAY diputuskan oleh model ML
  float baselineCm = 0;
  uint64_t lightSum = 0;
  uint32_t lightSamples = 0;
  SessionResult result = RES_NONE;
  EndReason endReason = END_NONE;
  uint32_t avgLight() const { return lightSamples ? (uint32_t)(lightSum / lightSamples) : 0; }
};

inline int roomDarkness(int lightRaw, bool brightIsLow) {
  if (lightRaw < 0) lightRaw = 0;
  if (lightRaw > 4095) lightRaw = 4095;
  return brightIsLow ? lightRaw : 4095 - lightRaw;
}

inline int lightPercent(int lightRaw, bool brightIsLow) {
  return 100 - (roomDarkness(lightRaw, brightIsLow) * 100L) / 4095;
}

inline int brightnessFromLight(int lightRaw, bool brightIsLow, int minB = 60, int maxB = 200) {
  long d = roomDarkness(lightRaw, brightIsLow);
  return (int)(minB + (d * (maxB - minB)) / 4095);
}

class FocusCore {
 public:
  FocusParams p = paramsNormal();
  FocusState state = ST_IDLE;
  SessionSummary s;
  SessionSummary last;
  bool paused = false;
  bool dockLifted = false;
  uint32_t dockLiftAt = 0;
  uint32_t awayAt = 0;
  uint32_t resultAt = 0;
  uint32_t rejectAt = 0;
  bool rejectedRecently = false;
  uint32_t sessionSeq = 0;
  float lastDistance = 400.0f;
  bool awayDecidedByMl = false;   // sumber keputusan AWAY terakhir (true = model ML)

  void begin(const FocusParams& params, uint32_t now) {
    p = params; state = ST_IDLE; lastTick = now; evHead = evTail = 0;
  }

  bool inSession() const { return state == ST_FOCUS || state == ST_AWAY; }

  float awayThreshold() const {
    return (inSession() ? s.baselineCm : 60.0f) + p.awayDeltaCm;
  }

  bool present() const { return lastDistance <= awayThreshold(); }

  uint32_t remainingMs() const {
    if (!inSession()) return state == ST_RESULT ? 0 : p.sessionMs;
    return s.focusMs >= s.targetMs ? 0 : s.targetMs - s.focusMs;
  }

  uint32_t dockLeftMs(uint32_t now) const {
    if (!dockLifted) return 0;
    uint32_t used = now - dockLiftAt;
    return used >= p.dockToleranceMs ? 0 : p.dockToleranceMs - used;
  }

  const char* stateName() const {
    switch (state) {
      case ST_IDLE: return "IDLE";
      case ST_READY: return "READY";
      case ST_FOCUS: return "FOCUS";
      case ST_AWAY: return "AWAY";
      default: return resultName(last.result);
    }
  }

  static const char* resultName(SessionResult r) {
    switch (r) {
      case RES_SELESAI: return "SELESAI";
      case RES_END_PAKSA: return "END_PAKSA";
      case RES_DITINGGAL: return "DITINGGAL";
      default: return "NONE";
    }
  }

  static const char* endReasonName(EndReason r) {
    switch (r) {
      case END_TIMEOUT: return "waktu_habis";
      case END_BUTTON: return "tombol_end";
      case END_DOCK: return "hp_diangkat";
      case END_DASHBOARD: return "dashboard";
      case END_AWAY: return "ditinggal";
      default: return "none";
    }
  }

  static const char* eventName(EventType e) {
    switch (e) {
      case EV_SESSION_START: return "SESSION_START";
      case EV_AWAY_START: return "AWAY_START";
      case EV_AWAY_END: return "AWAY_END";
      case EV_TIMER_PAUSE: return "TIMER_PAUSE";
      case EV_DOCK_LIFTED: return "DOCK_LIFTED";
      case EV_DOCK_RETURNED: return "DOCK_RETURNED";
      case EV_SESSION_END: return "SESSION_END";
      case EV_START_REJECTED: return "START_REJECTED";
      case EV_ML_PREDICTION: return "ML_PREDICTION";
      default: return "NONE";
    }
  }

  bool popEvent(EventType& e) {
    if (evHead == evTail) return false;
    e = evQ[evTail]; evTail = (evTail + 1) % EVQ; return true;
  }

  void update(uint32_t now, const FocusInputs& in) {
    uint32_t dt = now - lastTick;
    lastTick = now;
    lastDistance = in.distanceCm;
    if (rejectedRecently && now - rejectAt > 2000) rejectedRecently = false;

    switch (state) {
      case ST_IDLE:
        if (in.startPressed || in.cmdStart) {
          push(EV_START_REJECTED); rejectAt = now; rejectedRecently = true;
        }
        if (in.dock) { state = ST_READY; rejectedRecently = false; }
        break;

      case ST_READY:
        if (!in.dock) { state = ST_IDLE; break; }
        if (in.startPressed || in.cmdStart) {
          startSession(now, in.cmdStart && in.cmdDurationMs ? in.cmdDurationMs : p.sessionMs,
                       in.distanceCm);
        }
        break;

      case ST_FOCUS:
      case ST_AWAY:
        runSession(now, dt, in);
        break;

      case ST_RESULT:
        if (now - resultAt >= p.resultHoldMs) state = in.dock ? ST_READY : ST_IDLE;
        break;
    }
  }

 private:
  static const int EVQ = 16;
  EventType evQ[EVQ];
  int evHead = 0, evTail = 0;
  uint32_t lastTick = 0;
  bool farFlag = false, nearFlag = false;
  uint32_t farSince = 0, nearSince = 0;

  void push(EventType e) {
    int next = (evHead + 1) % EVQ;
    if (next == evTail) return;
    evQ[evHead] = e; evHead = next;
  }

  void startSession(uint32_t now, uint32_t targetMs, float distanceCm) {
    s = SessionSummary();
    s.startMs = now;
    s.targetMs = targetMs;
    s.baselineCm = clampBaselineCm(distanceCm);
    paused = false; dockLifted = false;
    farFlag = nearFlag = false;
    sessionSeq++;
    state = ST_FOCUS;
    push(EV_SESSION_START);
  }

  void endSession(uint32_t now, SessionResult r, EndReason why) {
    if (state == ST_AWAY) s.awayTotalMs += now - awayAt;
    s.result = r; s.endReason = why; s.endMs = now;
    last = s;
    state = ST_RESULT; resultAt = now;
    dockLifted = false; paused = false;
    push(EV_SESSION_END);
  }

  void runSession(uint32_t now, uint32_t dt, const FocusInputs& in) {
    bool counting = !dockLifted && (state == ST_FOCUS || !paused);
    if (counting) s.focusMs += dt;
    s.lightSum += (uint32_t)in.lightRaw; s.lightSamples++;

    if (in.endPressed) { endSession(now, RES_END_PAKSA, END_BUTTON); return; }
    if (in.cmdStop)    { endSession(now, RES_END_PAKSA, END_DASHBOARD); return; }

    if (!in.dock) {
      if (!dockLifted) {
        dockLifted = true; dockLiftAt = now; s.dockLiftCount++;
        push(EV_DOCK_LIFTED);
      } else if (now - dockLiftAt >= p.dockToleranceMs) {
        endSession(now, RES_END_PAKSA, END_DOCK); return;
      }
    } else if (dockLifted) {
      dockLifted = false;
      push(EV_DOCK_RETURNED);
    }

    if (s.focusMs >= s.targetMs) { s.focusMs = s.targetMs; endSession(now, RES_SELESAI, END_TIMEOUT); return; }

    bool far = decideAway(in.mlAway, in.distanceCm, s.baselineCm, p.awayDeltaCm);
    if (state == ST_FOCUS) {
      nearFlag = false;
      if (far) {
        if (!farFlag) { farFlag = true; farSince = now; }
        if (now - farSince >= p.confirmAwayMs) {
          state = ST_AWAY; awayAt = farSince; paused = false; farFlag = false;
          s.awayCount++;
          awayDecidedByMl = in.mlAway >= 0;
          if (awayDecidedByMl) s.awayByMlCount++;
          if (s.firstAwayMs < 0) s.firstAwayMs = (int32_t)s.focusMs;
          push(EV_AWAY_START);
        }
      } else {
        farFlag = false;
      }
    } else {
      if (now - awayAt >= p.abandonAfterMs) { endSession(now, RES_DITINGGAL, END_AWAY); return; }
      if (!paused && now - awayAt >= p.pauseAfterMs) { paused = true; push(EV_TIMER_PAUSE); }
      if (!far) {
        if (!nearFlag) { nearFlag = true; nearSince = now; }
        if (now - nearSince >= p.confirmBackMs) {
          s.awayTotalMs += nearSince - awayAt;
          state = ST_FOCUS; paused = false; nearFlag = false;
          push(EV_AWAY_END);
        }
      } else {
        nearFlag = false;
      }
    }
  }
};
