"""Rekam dataset langsung dari dashboard (tanpa terminal dan tanpa kabel USB).

Lampu ESP32 sudah mengirim data sensor ke topik MQTT `.../telemetry` (tiap 3 detik, mode demo tiap 2 detik).
Perekam ini "menangkap" data itu ketika admin menekan tombol Mulai rekam, lalu menyimpannya ke file dataset
yang SAMA dan dengan format yang SAMA seperti `ml/collect_dataset.py` (kolom, take_id, validasi rentang sensor),
sehingga notebook Colab dan `train_stage3.py` tidak perlu diubah.

Kalibrasi jarak duduk normal meniru perintah Serial `baseline`: patokan diambil dari median 3 bacaan jarak, lalu
`distance_delta` = jarak - patokan (hanya di luar sesi fokus; di dalam sesi firmware sudah memakai patokan sesi).
"""
from __future__ import annotations

import csv
import importlib.util
import io
import json
import shutil
import statistics
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

# State di luar sesi fokus: firmware menghitung distance_delta dari patokan diam (idleBaselineCm)
IDLE_STATES = {"", "IDLE", "READY", "SELESAI", "END_PAKSA", "DITINGGAL"}
CALIBRATION_READINGS = 3
MIN_SAMPLES, MAX_SAMPLES = 5, 300
FINISHED_KEEP_SEC = 600  # hasil take terakhir tetap ditampilkan 10 menit


def load_collector(project_dir: Path) -> ModuleType:
    """Muat `ml/collect_dataset.py` supaya format & validasinya dipakai bersama (satu sumber kebenaran)."""
    path = project_dir / "ml" / "collect_dataset.py"
    spec = importlib.util.spec_from_file_location("focuslamp_collect_dataset", path)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def clamp_baseline(cm: float) -> float:
    """Sama dengan clampBaselineCm() di firmware (focus_logic.h)."""
    return min(150.0, max(20.0, cm))


class RecorderError(ValueError):
    """Permintaan yang tidak bisa dijalankan (pesan siap ditampilkan ke pengguna)."""


class DatasetRecorder:
    def __init__(self, dataset_path: Path, project_dir: Path, collector: ModuleType | None = None):
        self.path = Path(dataset_path)
        self.load_error: str | None = None
        try:
            self.cd = collector or load_collector(project_dir)
        except Exception as exc:  # pragma: no cover - hanya bila folder ml/ tidak ikut
            self.cd = None
            self.load_error = f"File ml/collect_dataset.py tidak ditemukan ({exc})."
        self.lock = threading.RLock()
        self.jobs: dict[str, dict[str, Any]] = {}
        self.baselines: dict[str, dict[str, Any]] = {}
        self.calibrations: dict[str, dict[str, Any]] = {}
        self.last_seen: dict[str, float] = {}
        self.last_sample: dict[str, dict[str, Any]] = {}
        self.intervals: dict[str, list[float]] = {}
        self._last_ts: dict[str, Any] = {}

    # ------------------------------------------------------------------ data masuk dari MQTT
    def feed(self, device: str, data: dict[str, Any]) -> None:
        """Dipanggil jembatan MQTT untuk setiap pesan telemetry (thread MQTT)."""
        if self.cd is None:
            return
        now = time.time()
        with self.lock:
            ts = data.get("ts")
            if isinstance(ts, (int, float)) and ts > 1_000_000_000 and self._last_ts.get(device) == ts:
                return  # pesan dobel (QoS 1 bisa terkirim ulang)
            self._last_ts[device] = ts
            prev = self.last_seen.get(device)
            if prev is not None and 0.5 < now - prev < 30:
                gaps = self.intervals.setdefault(device, [])
                gaps.append(now - prev)
                del gaps[:-5]
            self.last_seen[device] = now

            sample = self.cd.parse_mqtt_telemetry(json.dumps({k: v for k, v in data.items() if not k.startswith("_")}))
            job = self.jobs.get(device)
            if sample is None:
                if job and job["status"] == "recording":
                    job["rejected"] += 1
                return
            state = str(data.get("state") or "").strip().upper()

            cal = self.calibrations.get(device)
            if cal is not None:
                cal["readings"].append(sample["distance_cm"])
                if len(cal["readings"]) >= CALIBRATION_READINGS:
                    cm = round(clamp_baseline(statistics.median(cal["readings"])), 1)
                    self.baselines[device] = {"cm": cm, "at": now, "readings": list(cal["readings"])}
                    del self.calibrations[device]

            row = dict(sample)
            base = self.baselines.get(device)
            if base is not None and state in IDLE_STATES:
                row["distance_delta"] = round(row["distance_cm"] - base["cm"], 2)
            # Kartu sensor di dashboard menampilkan nilai yang sama persis dengan yang akan tersimpan
            self.last_sample[device] = {**row, "state": state, "demo": bool(data.get("demo")), "at": now}

            if job is None or job["status"] != "recording":
                return
            row["timestamp_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            row["state"] = state
            job["rows"].append(row)
            if len(job["rows"]) >= job["target"]:
                self._save(device, job)

    def _save(self, device: str, job: dict[str, Any]) -> None:
        rows = [{k: v for k, v in r.items() if k != "state"} for r in job["rows"]]
        try:
            take_id = self.cd.next_take_id(self.path, job["label"])
            self.cd.append_rows_to_csv(self.path, rows, job["label"], take_id=take_id)
        except Exception as exc:
            job.update(status="error", message=f"Gagal menyimpan ke {self.path.name}: {exc}", finished_at=time.time())
            return
        job.update(status="saved", take_id=take_id, finished_at=time.time(),
                   message=f"{len(rows)} baris {job['label']} tersimpan sebagai {take_id}.")

    # ------------------------------------------------------------------ perintah dari dashboard
    def _check_ready(self) -> None:
        if self.cd is None:
            raise RecorderError(self.load_error or "Perekam dataset tidak tersedia.")

    def start(self, device: str, label: str, samples: int) -> dict[str, Any]:
        self._check_ready()
        if label not in self.cd.CLASSES.values():
            raise RecorderError(f"Kondisi tidak dikenal: {label}")
        if not MIN_SAMPLES <= int(samples) <= MAX_SAMPLES:
            raise RecorderError(f"Jumlah baris harus {MIN_SAMPLES}–{MAX_SAMPLES}.")
        with self.lock:
            job = self.jobs.get(device)
            if job and job["status"] == "recording":
                raise RecorderError("Masih ada rekaman yang berjalan untuk lampu ini. Tunggu selesai atau batalkan dulu.")
            if device in self.calibrations:
                raise RecorderError("Kalibrasi jarak masih berjalan. Tunggu beberapa detik.")
            self.jobs[device] = {
                "label": label, "target": int(samples), "rows": [], "rejected": 0, "status": "recording",
                "started_at": time.time(), "finished_at": None, "take_id": None,
                "next_take_id": self.cd.next_take_id(self.path, label),
                "calibrated": device in self.baselines, "message": "",
            }
        return self.status(device)

    def cancel(self, device: str) -> dict[str, Any]:
        with self.lock:
            job = self.jobs.get(device)
            if job and job["status"] == "recording":
                job.update(status="cancelled", finished_at=time.time(),
                           message=f"Rekaman dibatalkan, {len(job['rows'])} baris dibuang (tidak disimpan).")
            self.calibrations.pop(device, None)
        return self.status(device)

    def calibrate(self, device: str) -> dict[str, Any]:
        self._check_ready()
        with self.lock:
            job = self.jobs.get(device)
            if job and job["status"] == "recording":
                raise RecorderError("Tidak bisa kalibrasi saat sedang merekam.")
            self.calibrations[device] = {"readings": [], "started_at": time.time()}
        return self.status(device)

    # ------------------------------------------------------------------ status & ringkasan
    def status(self, device: str) -> dict[str, Any]:
        now = time.time()
        with self.lock:
            job = self.jobs.get(device)
            if job and job["status"] != "recording" and now - (job["finished_at"] or now) > FINISHED_KEEP_SEC:
                del self.jobs[device]
                job = None
            seen = self.last_seen.get(device)
            gaps = self.intervals.get(device) or []
            cal = self.calibrations.get(device)
            base = self.baselines.get(device)
            out: dict[str, Any] = {
                "device_code": device,
                "available": self.cd is not None,
                "load_error": self.load_error,
                "last_seen_sec": None if seen is None else round(now - seen, 1),
                "interval_sec": round(statistics.median(gaps), 1) if gaps else None,
                "last_sample": dict(self.last_sample[device]) if device in self.last_sample else None,
                "baseline_cm": base["cm"] if base else None,
                "calibrating": None if cal is None else {"got": len(cal["readings"]), "need": CALIBRATION_READINGS},
                "job": None,
            }
            if out["last_sample"]:
                out["last_sample"].pop("at", None)
            if job:
                out["job"] = {k: job[k] for k in ("label", "target", "rejected", "status", "take_id", "next_take_id",
                                                  "calibrated", "message")}
                out["job"]["count"] = len(job["rows"])
                out["job"]["elapsed_sec"] = round((job["finished_at"] or now) - job["started_at"], 1)
                out["job"]["recent"] = [
                    {k: r[k] for k in ("distance_cm", "distance_std", "distance_delta", "light_pct", "dock", "state")}
                    for r in job["rows"][-5:]
                ]
        return out

    def summary(self) -> dict[str, Any]:
        self._check_ready()
        with self.lock:
            total, counts = self.cd.summarize_dataset(self.path)
            takes = self.cd.summarize_takes(self.path)
            take_rows = self._take_rows()
        classes = []
        for label in self.cd.CLASSES.values():
            classes.append({
                "label": label,
                "description": self.cd.CLASS_DESCRIPTIONS[label],
                "rows": counts.get(label, 0),
                "takes": len(takes.get(label, set())),
            })
        return {
            "path": str(self.path),
            "file_name": self.path.name,
            "exists": self.path.exists(),
            "total_rows": total,
            "min_rows": self.cd.MIN_STAGE3_ROWS,
            "min_takes_per_class": self.cd.MIN_TAKES_PER_CLASS,
            "classes": classes,
            "takes": take_rows,
            "ready_for_training": total >= self.cd.MIN_STAGE3_ROWS
            and all(c["takes"] >= self.cd.MIN_TAKES_PER_CLASS for c in classes),
        }

    def _take_rows(self) -> list[dict[str, Any]]:
        """Daftar take berurutan dari file (untuk ditampilkan & dihapus bila salah rekam)."""
        _, rows = self.cd._read_existing(self.path)
        order: dict[str, dict[str, Any]] = {}
        for r in rows:
            tid = (r.get("take_id") or "").strip()
            if not tid:
                continue
            item = order.setdefault(tid, {"take_id": tid, "label": (r.get("label") or "").strip(), "rows": 0,
                                          "first_utc": r.get("timestamp_utc", "")})
            item["rows"] += 1
        return list(order.values())

    def delete_take(self, take_id: str) -> dict[str, Any]:
        """Hapus satu take yang salah rekam. File lama dicadangkan dulu ke `<nama>.bak.csv`."""
        self._check_ready()
        take_id = take_id.strip()
        with self.lock:
            header, rows = self.cd._read_existing(self.path)
            keep = [r for r in rows if (r.get("take_id") or "").strip() != take_id]
            removed = len(rows) - len(keep)
            if not removed:
                raise RecorderError(f"Take {take_id} tidak ada di dataset.")
            backup = self.path.with_name(self.path.stem + ".bak.csv")
            shutil.copy2(self.path, backup)
            with self.path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=header or self.cd.CSV_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(keep)
        return {"ok": True, "removed": removed, "backup": backup.name,
                "message": f"Take {take_id} ({removed} baris) dihapus. Cadangan file lama: {backup.name}"}

    def csv_bytes(self) -> bytes:
        if not self.path.exists():
            buf = io.StringIO()
            csv.writer(buf).writerow(self.cd.CSV_COLUMNS if self.cd else [])
            return buf.getvalue().encode("utf-8")
        return self.path.read_bytes()
