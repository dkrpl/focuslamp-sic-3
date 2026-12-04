"""Unit test untuk parser & writer ml/collect_dataset.py."""
from pathlib import Path

from ml.collect_dataset import (
    append_rows_to_csv,
    parse_mqtt_telemetry,
    parse_serial_csv_line,
    summarize_dataset,
)


def test_parse_serial_csv_line_valid():
    row = parse_serial_csv_line("CSV_DATA,52.40,1.15,-2.60,1200,71,1\r\n")
    assert row == {
        "distance_cm": 52.4,
        "distance_std": 1.15,
        "distance_delta": -2.6,
        "light_raw": 1200,
        "light_pct": 71,
        "dock": 1,
    }


def test_parse_serial_csv_line_ignores_non_csv_and_invalid():
    assert parse_serial_csv_line("[WIFI] Tersambung") is None
    assert parse_serial_csv_line("CSV_DATA,999.0,1.0,0.0,1000,50,1") is None
    assert parse_serial_csv_line("CSV_DATA,50.0,1.0,0.0,1000,150,1") is None
    assert parse_serial_csv_line("CSV_DATA,bad,line") is None


def test_parse_mqtt_telemetry_valid():
    payload = (
        '{"device":"fl-01","distance_cm":54.2,"distance_std":0.85,'
        '"distance_delta":-0.8,"light_raw":3400,"light_pct":17,"dock":true}'
    )
    row = parse_mqtt_telemetry(payload)
    assert row is not None
    assert row["distance_cm"] == 54.2
    assert row["light_pct"] == 17
    assert row["dock"] == 1


def test_append_rows_and_summarize(tmp_path: Path):
    csv_file = tmp_path / "dataset.csv"
    sample = {
        "distance_cm": 55.0,
        "distance_std": 0.9,
        "distance_delta": 0.0,
        "light_raw": 1100,
        "light_pct": 73,
        "dock": 1,
    }
    append_rows_to_csv(csv_file, [sample, sample], "OPTIMAL_FOCUS")
    append_rows_to_csv(csv_file, [sample], "LOW_LIGHT_RISK")

    total, counts = summarize_dataset(csv_file)
    assert total == 3
    assert counts["OPTIMAL_FOCUS"] == 2
    assert counts["LOW_LIGHT_RISK"] == 1


def test_each_append_is_one_take_and_takes_are_counted(tmp_path: Path):
    from ml.collect_dataset import next_take_id, summarize_takes

    csv_file = tmp_path / "dataset.csv"
    sample = {
        "distance_cm": 55.0,
        "distance_std": 0.9,
        "distance_delta": 0.0,
        "light_raw": 1100,
        "light_pct": 73,
        "dock": 1,
    }
    assert next_take_id(csv_file, "AWAY") == "AWAY-T01"
    append_rows_to_csv(csv_file, [sample, sample], "AWAY")
    append_rows_to_csv(csv_file, [sample], "AWAY")
    append_rows_to_csv(csv_file, [sample], "DISTRACTED", take_id="DISTRACTED-T01")
    takes = summarize_takes(csv_file)
    assert takes["AWAY"] == {"AWAY-T01", "AWAY-T02"}
    assert takes["DISTRACTED"] == {"DISTRACTED-T01"}
    assert next_take_id(csv_file, "AWAY") == "AWAY-T03"


def test_legacy_csv_without_take_id_is_upgraded(tmp_path: Path):
    from ml.collect_dataset import summarize_takes

    csv_file = tmp_path / "dataset.csv"
    csv_file.write_text(
        "timestamp_utc,distance_cm,distance_std,distance_delta,light_raw,light_pct,dock,label\n"
        "t,55,1,0,1000,70,1,OPTIMAL_FOCUS\n"
        "t,56,1,1,1000,70,1,OPTIMAL_FOCUS\n"
        "t,180,2,125,1000,70,1,AWAY\n",
        encoding="utf-8",
    )
    sample = {"distance_cm": 55.0, "distance_std": 0.9, "distance_delta": 0.0,
              "light_raw": 1100, "light_pct": 73, "dock": 1}
    append_rows_to_csv(csv_file, [sample], "OPTIMAL_FOCUS")
    takes = summarize_takes(csv_file)
    assert takes["OPTIMAL_FOCUS"] == {"OPTIMAL_FOCUS-L01", "OPTIMAL_FOCUS-T02"}
    assert takes["AWAY"] == {"AWAY-L01"}
