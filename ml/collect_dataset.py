"""Skrip pengumpulan dataset REAL dari sensor fisik ESP32 FocusLamp (Stage 3).

Mendukung dua jalur input:
  1. USB Serial (`--source serial --port COM3`) — paling praktis, tanpa butuh WiFi.
  2. MQTT EMQX (`--source mqtt`) — membaca langsung dari topic telemetry.

Contoh pemakaian:
  python ml/collect_dataset.py --source serial --port COM3
  python ml/collect_dataset.py --source mqtt --device fl-01

Cara merekam yang disarankan (supaya hasil evaluasi model jujur):
  - Rekam tiap kelas dalam BEBERAPA pengambilan pendek ("take"), misalnya 4-5 take x 20 baris.
  - Ganti variasi di tiap take: orang yang duduk, posisi kursi, jam/cahaya ruangan.
  - Setiap take otomatis diberi `take_id` (contoh: OPTIMAL_FOCUS-T03). Saat training, data
    dibagi train/test PER TAKE, sehingga model diuji pada rekaman yang belum pernah dilihatnya.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import ssl
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CLASSES: dict[str, str] = {
    "1": "OPTIMAL_FOCUS",
    "2": "LOW_LIGHT_RISK",
    "3": "DISTRACTED",
    "4": "AWAY",
}

CLASS_DESCRIPTIONS: dict[str, str] = {
    "OPTIMAL_FOCUS": "Duduk tenang di depan meja, HP di dock, cahaya ruangan memadai",
    "LOW_LIGHT_RISK": "Duduk tenang di depan meja, HP di dock, ruangan gelap / lampu kamar dimatikan",
    "DISTRACTED": "Postur gelisah / bergerak menjauh-mendekat, atau HP diangkat dari dock",
    "AWAY": "Pengguna meninggalkan meja belajar (kosong di depan sensor HC-SR04)",
}

CSV_COLUMNS = [
    "timestamp_utc",
    "take_id",
    "distance_cm",
    "distance_std",
    "distance_delta",
    "light_raw",
    "light_pct",
    "dock",
    "label",
]

MIN_STAGE3_ROWS = 150
MIN_TAKES_PER_CLASS = 3          # minimal take per kelas agar split per take bisa dilakukan
DEFAULT_SAMPLES_PER_TAKE = 20    # 20 baris x 2 detik = +-40 detik per take
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "data" / "dataset_focuslamp_stage3.csv"


def parse_serial_csv_line(line: str) -> dict[str, Any] | None:
    """Parse satu baris output Serial ESP32 berformat:
    CSV_DATA,<distance_cm>,<distance_std>,<distance_delta>,<light_raw>,<light_pct>,<dock>
    """
    text = line.strip()
    if not text.startswith("CSV_DATA,"):
        return None
    parts = text.split(",")
    if len(parts) != 7:
        return None
    try:
        distance_cm = float(parts[1])
        distance_std = float(parts[2])
        distance_delta = float(parts[3])
        light_raw = int(float(parts[4]))
        light_pct = int(float(parts[5]))
        dock = int(float(parts[6]))
    except ValueError:
        return None

    return _validate_sample(
        distance_cm=distance_cm,
        distance_std=distance_std,
        distance_delta=distance_delta,
        light_raw=light_raw,
        light_pct=light_pct,
        dock=dock,
    )


def parse_mqtt_telemetry(payload: str | bytes) -> dict[str, Any] | None:
    """Parse payload JSON dari topic sic8/focuslamp/<device>/telemetry."""
    try:
        data = json.loads(payload.decode("utf-8") if isinstance(payload, bytes) else payload)
    except (ValueError, UnicodeDecodeError):
        return None
    try:
        distance_cm = float(data["distance_cm"])
        distance_std = float(data.get("distance_std", 0.0))
        distance_delta = float(data.get("distance_delta", distance_cm - 55.0))
        light_raw = int(data["light_raw"])
        light_pct = int(data["light_pct"])
        dock_val = data["dock"]
        dock = 1 if (dock_val is True or dock_val == 1 or str(dock_val).lower() == "true") else 0
    except (KeyError, TypeError, ValueError):
        return None

    return _validate_sample(
        distance_cm=distance_cm,
        distance_std=distance_std,
        distance_delta=distance_delta,
        light_raw=light_raw,
        light_pct=light_pct,
        dock=dock,
    )


def _validate_sample(
    distance_cm: float,
    distance_std: float,
    distance_delta: float,
    light_raw: int,
    light_pct: int,
    dock: int,
) -> dict[str, Any] | None:
    """Tolak bacaan sensor yang rusak / di luar rentang fisik wajar."""
    if not (0.0 <= distance_cm <= 400.0):
        return None
    if not (0.0 <= distance_std <= 200.0):
        return None
    if not (-200.0 <= distance_delta <= 400.0):
        return None
    if not (0 <= light_raw <= 4095):
        return None
    if not (0 <= light_pct <= 100):
        return None
    if dock not in (0, 1):
        return None
    return {
        "distance_cm": round(distance_cm, 2),
        "distance_std": round(distance_std, 2),
        "distance_delta": round(distance_delta, 2),
        "light_raw": light_raw,
        "light_pct": light_pct,
        "dock": dock,
    }


def _read_existing(csv_path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return [], []
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def _upgrade_legacy_csv(csv_path: Path) -> None:
    """Dataset lama (tanpa kolom take_id) diberi take_id per blok label yang berurutan."""
    header, rows = _read_existing(csv_path)
    if not header or "take_id" in header:
        return
    counters: Counter = Counter()
    prev_label = None
    current_take = ""
    for r in rows:
        lbl = (r.get("label") or "").strip()
        if lbl != prev_label:
            counters[lbl] += 1
            current_take = f"{lbl}-L{counters[lbl]:02d}"
            prev_label = lbl
        r["take_id"] = current_take
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def next_take_id(csv_path: Path, label: str) -> str:
    """Buat take_id berikutnya untuk label tertentu, contoh: OPTIMAL_FOCUS-T03."""
    takes = summarize_takes(csv_path).get(label, set())
    # Pakai nomor terbesar + 1 (bukan jumlah take), supaya setelah satu take dihapus
    # nomor baru tidak bentrok dengan take yang masih ada.
    nums = [int(m.group(1)) for t in takes if (m := re.search(r"-[A-Z](\d+)$", t))]
    return f"{label}-T{max([len(takes), *nums]) + 1:02d}"


def append_rows_to_csv(
    csv_path: Path, rows: list[dict[str, Any]], label: str, take_id: str | None = None
) -> int:
    """Tambahkan baris berlabel ke file CSV (append-safe, membuat header otomatis).

    Satu kali pemanggilan = satu take (satu pengambilan rekaman) dengan take_id yang sama.
    """
    if label not in CLASSES.values():
        raise ValueError(f"Label tidak valid: {label}")
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    _upgrade_legacy_csv(csv_path)
    take = take_id or next_take_id(csv_path, label)
    file_exists = csv_path.exists() and csv_path.stat().st_size > 0
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if not file_exists:
            writer.writeheader()
        for r in rows:
            writer.writerow(
                {
                    "timestamp_utc": r.get("timestamp_utc")
                    or datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "take_id": take,
                    "distance_cm": r["distance_cm"],
                    "distance_std": r["distance_std"],
                    "distance_delta": r["distance_delta"],
                    "light_raw": r["light_raw"],
                    "light_pct": r["light_pct"],
                    "dock": r["dock"],
                    "label": label,
                }
            )
    return len(rows)


def summarize_dataset(csv_path: Path) -> tuple[int, Counter]:
    """Hitung total baris & distribusi per kelas pada file CSV."""
    counts: Counter = Counter()
    _, rows = _read_existing(csv_path)
    for row in rows:
        lbl = (row.get("label") or "").strip()
        if lbl:
            counts[lbl] += 1
    return sum(counts.values()), counts


def summarize_takes(csv_path: Path) -> dict[str, set[str]]:
    """Kumpulan take_id per kelas (kosong bila CSV lama belum punya take_id)."""
    takes: dict[str, set[str]] = {}
    _, rows = _read_existing(csv_path)
    for row in rows:
        lbl = (row.get("label") or "").strip()
        tid = (row.get("take_id") or "").strip()
        if lbl and tid:
            takes.setdefault(lbl, set()).add(tid)
    return takes


def print_summary(csv_path: Path) -> None:
    total, counts = summarize_dataset(csv_path)
    takes = summarize_takes(csv_path)
    print(f"\n=== Ringkasan Dataset ({csv_path}) ===")
    for name in CLASSES.values():
        n_take = len(takes.get(name, set()))
        flag = "" if n_take >= MIN_TAKES_PER_CLASS else f"  <- tambah {MIN_TAKES_PER_CLASS - n_take} take lagi"
        print(f"  - {name:<16}: {counts.get(name, 0):>4} baris, {n_take} take{flag}")
    status = "MEMENUHI (>= 150 baris)" if total >= MIN_STAGE3_ROWS else f"KURANG {MIN_STAGE3_ROWS - total} baris lagi"
    print(f"  TOTAL           : {total:>4} baris  [{status}]")
    print(f"  Saran: minimal {MIN_TAKES_PER_CLASS} take per kelas, ganti orang/posisi/cahaya di tiap take.\n")


def collect_via_serial(port: str, baud: int, output: Path, samples_per_round: int) -> None:
    try:
        import serial  # type: ignore
    except ImportError:
        raise SystemExit("Package pyserial belum terpasang. Jalankan: pip install pyserial")

    print(f"[SERIAL] Membuka {port} @ {baud} baud...")
    with serial.Serial(port, baud, timeout=1.5) as ser:
        time.sleep(2.0)
        ser.reset_input_buffer()
        ser.write(b"csv on\n")
        ser.flush()
        print("[SERIAL] Perintah `csv on` dikirim ke ESP32.")
        try:
            while True:
                print_summary(output)
                print("Pilih kelas yang akan direkam:")
                for k, v in CLASSES.items():
                    print(f"  [{k}] {v:<16} — {CLASS_DESCRIPTIONS[v]}")
                print("  [b] Kalibrasi jarak duduk normal (lakukan sekali di awal & tiap ganti orang/kursi)")
                print("  [q] Selesai & keluar")
                choice = input("Pilihan (1/2/3/4/b/q): ").strip().lower()
                if choice == "q":
                    break
                if choice == "b":
                    input("Duduk di posisi belajar normal (tegak, menghadap lampu), lalu tekan ENTER...")
                    ser.reset_input_buffer()
                    ser.write(b"baseline\n")
                    ser.flush()
                    deadline = time.time() + 3
                    while time.time() < deadline:
                        msg = ser.readline().decode("utf-8", errors="ignore").strip()
                        if "Baseline" in msg:
                            print(f"[OK] {msg}")
                            break
                    else:
                        print("[INFO] Perintah kalibrasi dikirim (balasan ESP32 tidak terbaca, tidak masalah).")
                    continue
                if choice not in CLASSES:
                    print("Pilihan tidak valid.")
                    continue
                label = CLASSES[choice]
                n_str = input(f"Jumlah sampel untuk {label} [default {samples_per_round}]: ").strip()
                target = int(n_str) if n_str.isdigit() and int(n_str) > 0 else samples_per_round

                take_id = next_take_id(output, label)
                input(
                    f"[{take_id}] Posisikan skenario `{label}` (variasikan orang/posisi/cahaya dari take sebelumnya), "
                    f"lalu tekan ENTER untuk merekam {target} baris (+-{target * 2} detik)..."
                )
                ser.reset_input_buffer()
                captured: list[dict[str, Any]] = []
                while len(captured) < target:
                    raw = ser.readline().decode("utf-8", errors="ignore")
                    sample = parse_serial_csv_line(raw)
                    if sample is None:
                        continue
                    captured.append(sample)
                    print(
                        f"  [{len(captured):>3}/{target}] dist={sample['distance_cm']}cm "
                        f"std={sample['distance_std']} light={sample['light_pct']}% dock={sample['dock']}"
                    )
                append_rows_to_csv(output, captured, label, take_id=take_id)
                print(f"[OK] {len(captured)} baris `{label}` ({take_id}) disimpan ke {output}")
        finally:
            ser.write(b"csv off\n")
            ser.flush()


def collect_via_mqtt(device: str, output: Path, samples_per_round: int) -> None:
    try:
        from dotenv import load_dotenv
        import paho.mqtt.client as mqtt  # type: ignore
    except ImportError:
        raise SystemExit("Install dependency dulu: pip install paho-mqtt python-dotenv")

    root = Path(__file__).resolve().parent.parent
    for env_path in (root / "backend-fastapi" / ".env", root / "web-streamlit" / ".env"):
        if env_path.exists():
            load_dotenv(env_path)
            break

    host = os.environ.get("MQTT_BROKER_HOST", "")
    port = int(os.environ.get("MQTT_BROKER_PORT", "8883"))
    user = os.environ.get("MQTT_USERNAME", "")
    password = os.environ.get("MQTT_PASSWORD", "")
    prefix = os.environ.get("MQTT_TOPIC_PREFIX", "sic8/focuslamp")
    if not host or not user:
        raise SystemExit("Isi MQTT_BROKER_HOST, MQTT_USERNAME, dan MQTT_PASSWORD di backend-fastapi/.env terlebih dahulu.")

    buffer: list[dict[str, Any]] = []
    recording = {"active": False, "target": 0}

    def on_connect(client, userdata, flags, reason_code, properties):
        topic = f"{prefix}/{device}/telemetry"
        client.subscribe(topic, qos=0)
        print(f"[MQTT] Tersambung ke {host}:{port}, subscribe `{topic}`")

    def on_message(client, userdata, msg):
        if not recording["active"] or len(buffer) >= recording["target"]:
            return
        sample = parse_mqtt_telemetry(msg.payload)
        if sample is not None:
            buffer.append(sample)
            print(
                f"  [{len(buffer):>3}/{recording['target']}] dist={sample['distance_cm']}cm "
                f"std={sample['distance_std']} light={sample['light_pct']}% dock={sample['dock']}"
            )

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"collector-{device}-{int(time.time())}")
    client.username_pw_set(user, password)
    if port != 1883:
        client.tls_set(tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(host, port, keepalive=60)
    client.loop_start()
    time.sleep(1.5)

    try:
        while True:
            print_summary(output)
            for k, v in CLASSES.items():
                print(f"  [{k}] {v:<16} — {CLASS_DESCRIPTIONS[v]}")
            print("  [q] Selesai & keluar")
            choice = input("Pilihan (1/2/3/4/q): ").strip().lower()
            if choice == "q":
                break
            if choice not in CLASSES:
                continue
            label = CLASSES[choice]
            n_str = input(f"Jumlah sampel untuk {label} [default {samples_per_round}]: ").strip()
            target = int(n_str) if n_str.isdigit() and int(n_str) > 0 else samples_per_round
            take_id = next_take_id(output, label)
            input(
                f"[{take_id}] Posisikan skenario `{label}` (variasikan orang/posisi/cahaya dari take sebelumnya), "
                f"lalu tekan ENTER untuk merekam {target} baris..."
            )
            buffer.clear()
            recording["target"] = target
            recording["active"] = True
            while len(buffer) < target:
                time.sleep(0.2)
            recording["active"] = False
            append_rows_to_csv(output, list(buffer), label, take_id=take_id)
            print(f"[OK] {len(buffer)} baris `{label}` ({take_id}) disimpan ke {output}")
    finally:
        client.loop_stop()
        client.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description="Kolektor dataset real sensor ESP32 FocusLamp (Stage 3)")
    parser.add_argument("--source", choices=["serial", "mqtt"], default="serial", help="Sumber data sensor (default: serial)")
    parser.add_argument("--port", default="COM3", help="Port USB Serial ESP32 (contoh: COM3 / /dev/ttyUSB0)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate Serial (default: 115200)")
    parser.add_argument("--device", default="fl-01", help="Kode perangkat untuk mode MQTT (default: fl-01)")
    parser.add_argument(
        "--samples",
        type=int,
        default=DEFAULT_SAMPLES_PER_TAKE,
        help=f"Jumlah baris per take (default: {DEFAULT_SAMPLES_PER_TAKE} = +-40 detik)",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Path file CSV keluaran")
    parser.add_argument("--list-ports", action="store_true", help="Tampilkan port USB yang terdeteksi lalu keluar")
    parser.add_argument("--summary", action="store_true", help="Tampilkan ringkasan dataset (jumlah baris & take) lalu keluar")
    args = parser.parse_args()

    if args.list_ports:
        try:
            from serial.tools import list_ports  # type: ignore
        except ImportError:
            raise SystemExit("Package pyserial belum terpasang. Jalankan: pip install pyserial")
        ports = list(list_ports.comports())
        if not ports:
            print("Tidak ada port terdeteksi. Cek kabel USB (harus kabel data) dan driver CP210x/CH340.")
        for p in ports:
            print(f"  {p.device:<8} {p.description}")
        return
    if args.summary:
        print_summary(args.output)
        return

    if args.source == "serial":
        collect_via_serial(args.port, args.baud, args.output, args.samples)
    else:
        collect_via_mqtt(args.device, args.output, args.samples)


if __name__ == "__main__":
    main()
