"""Unit test untuk pipeline training & evaluasi ML Stage 3."""
from pathlib import Path

import joblib
import pandas as pd

from ml.train_stage3 import (
    FEATURE_COLS,
    VALID_CLASSES,
    generate_bootstrap_test_dataset,
    load_and_clean_dataset,
    train_and_evaluate,
)


def test_training_pipeline_produces_all_stage3_metrics_and_artifacts(tmp_path: Path):
    csv_path = generate_bootstrap_test_dataset(tmp_path / "sample.csv", seed=123)
    df = load_and_clean_dataset(csv_path)
    assert len(df) >= 150
    assert df["label"].nunique() == 4

    out_dir = tmp_path / "artifacts"
    metrics = train_and_evaluate(csv_path, artifacts_dir=out_dir, is_real_sensor_data=False)

    assert metrics["accuracy"] >= 0.90
    assert metrics["precision_macro"] >= 0.90
    assert metrics["recall_macro"] >= 0.90
    assert metrics["f1_macro"] >= 0.90
    assert len(metrics["confusion_matrix"]) == 4
    assert (out_dir / "focus_classifier.joblib").exists()
    assert (out_dir / "metrics.json").exists()
    assert (out_dir / "edge_impulse_upload.csv").exists()
    # File Edge Impulse latih/uji dipisah per take: tidak ada take yang muncul di keduanya
    import pandas as pd
    tr = pd.read_csv(out_dir / "edge_impulse_train.csv")
    te = pd.read_csv(out_dir / "edge_impulse_test.csv")
    full = pd.read_csv(out_dir / "edge_impulse_upload.csv")
    assert list(tr.columns) == ["distance_cm", "distance_std", "distance_delta", "light_pct", "dock", "label"]
    assert len(tr) + len(te) == len(full) and len(te) > 0
    assert set(te["label"]) == set(full["label"])

    bundle = joblib.load(out_dir / "focus_classifier.joblib")
    model = bundle["model"]
    probe = pd.DataFrame(
        [
            {"distance_cm": 55.0, "distance_std": 1.0, "distance_delta": 0.0, "light_pct": 70, "dock": 1},
            {"distance_cm": 55.0, "distance_std": 1.1, "distance_delta": 0.0, "light_pct": 12, "dock": 1},
            {"distance_cm": 60.0, "distance_std": 8.0, "distance_delta": 5.0, "light_pct": 65, "dock": 0},
            {"distance_cm": 180.0, "distance_std": 2.0, "distance_delta": 125.0, "light_pct": 60, "dock": 1},
        ]
    )[FEATURE_COLS]
    preds = list(model.predict(probe))
    assert preds == VALID_CLASSES


def test_split_is_per_take_without_leakage(tmp_path: Path):
    from ml.train_stage3 import GROUP_COL, split_train_test

    csv_path = generate_bootstrap_test_dataset(tmp_path / "sample.csv", seed=7)
    df = load_and_clean_dataset(csv_path)
    tr, te, method, _ = split_train_test(df)
    assert method.startswith("per take")
    assert set(df.iloc[tr][GROUP_COL]).isdisjoint(set(df.iloc[te][GROUP_COL]))
    assert df.iloc[te]["label"].nunique() == 4


def test_split_falls_back_when_no_take_id(tmp_path: Path):
    from ml.train_stage3 import GROUP_COL, split_train_test

    csv_path = generate_bootstrap_test_dataset(tmp_path / "sample.csv", seed=7)
    df = load_and_clean_dataset(csv_path).drop(columns=[GROUP_COL])
    _, _, method, _ = split_train_test(df)
    assert method.startswith("acak per baris")


def test_metrics_include_cv_and_feature_importance(tmp_path: Path):
    csv_path = generate_bootstrap_test_dataset(tmp_path / "sample.csv", seed=11)
    m = train_and_evaluate(csv_path, artifacts_dir=tmp_path / "art", is_real_sensor_data=False)
    assert set(m["feature_importance"]) == set(FEATURE_COLS)
    assert m["cv_folds"] >= 2 and 0 <= m["cv_f1_macro_mean"] <= 1
    assert (tmp_path / "art" / "feature_importance.png").exists()
    assert (tmp_path / "art" / "class_distribution.png").exists()


def test_hanya_satu_algoritma_random_forest(tmp_path: Path):
    from sklearn.ensemble import RandomForestClassifier

    csv_path = generate_bootstrap_test_dataset(tmp_path / "sample.csv", seed=5)
    m = train_and_evaluate(csv_path, artifacts_dir=tmp_path / "art", is_real_sensor_data=False)
    assert m["model_name"] == m["best_model"] == "RandomForest"
    assert "model_comparison" not in m and m["model_params"]["n_estimators"] == 150
    bundle = joblib.load(tmp_path / "art" / "focus_classifier.joblib")
    assert isinstance(bundle["model"].steps[-1][1], RandomForestClassifier)
