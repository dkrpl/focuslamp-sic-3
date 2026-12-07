"""Pipeline Training, Evaluasi 4 Metrik, & Ekspor Model ML Stage 3 FocusLamp.

Algoritma: SATU model saja, yaitu Random Forest (scikit-learn).
  Random Forest = kumpulan banyak "pohon keputusan" kecil. Tiap pohon menebak kondisi pengguna dari
  data sensor, lalu jawaban yang paling banyak dipilih menjadi hasil akhir (voting).
  Dipilih karena: cocok untuk data tabel sensor yang kecil, tahan terhadap data berisik, tidak perlu
  banyak penyetelan, dan bisa menunjukkan fitur sensor mana yang paling berpengaruh.

Tahapan sesuai Study Case Guideline Stage 3 (hal. 3-4):
  Collect -> Clean -> Label -> Split (per take, +-80/20) -> Modeling -> Evaluation -> Export

Kenapa split PER TAKE (bukan acak per baris)?
  Baris yang direkam berurutan dalam satu take sangat mirip satu sama lain. Jika diacak per baris,
  baris "kembaran" bisa masuk ke data latih DAN data uji sekaligus, sehingga akurasi tampak terlalu
  tinggi. Dengan split per take, model diuji pada rekaman yang benar-benar belum pernah dilihatnya.

# Alur pembaruan model dari data sensor fisik:
# 1. Rekam dataset (>= 150 baris) dari ESP32 dengan:
#      python ml/collect_dataset.py --source serial --port COM3
# 2. Latih model memakai dataset tersebut dengan:
#      python ml/train_stage3.py
# 3. Upload `ml/artifacts/edge_impulse_train.csv` (Training) & `edge_impulse_test.csv` (Testing)
#    ke Edge Impulse untuk inferensi Edge AI langsung di ESP32 (lihat firmware/PANDUAN_EDGE_IMPULSE.md).
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.inspection import permutation_importance
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

FEATURE_COLS = ["distance_cm", "distance_std", "distance_delta", "light_pct", "dock"]
# Fitur aktif untuk model: distance_delta dikeluarkan di dalam pipeline karena bergantung pada
# kalibrasi baseline per take (rentan drift antar sesi), sedangkan 4 fitur lainnya stabil.
MODEL_FEATURE_COLS = ["distance_cm", "distance_std", "light_pct", "dock"]
MODEL_FEATURE_INDICES = [FEATURE_COLS.index(c) for c in MODEL_FEATURE_COLS]
LABEL_COL = "label"
GROUP_COL = "take_id"
VALID_CLASSES = ["OPTIMAL_FOCUS", "LOW_LIGHT_RISK", "DISTRACTED", "AWAY"]
MIN_REQUIRED_ROWS = 150

# Batas pembersihan glitch fisik sensor ultrasonik HC-SR04 (label-agnostic):
# - < 10 cm: near-field ringing / pantulan palsu sangat dekat pada meja belajar
# - >= 250 cm: nilai timeout firmware (250.0 cm) saat echo tidak kembali
# - distance_std > 35 cm: jendela rolling yang tercemar spike timeout 250 cm
HCSR04_MIN_VALID_CM = 10.0
HCSR04_TIMEOUT_CM = 250.0
MAX_VALID_DISTANCE_STD = 35.0

ML_DIR = Path(__file__).resolve().parent
DATA_DIR = ML_DIR / "data"
ARTIFACTS_DIR = ML_DIR / "artifacts"
REAL_DATASET_PATH = DATA_DIR / "dataset_focuslamp_stage3.csv"
BOOTSTRAP_DATASET_PATH = DATA_DIR / "bootstrap_test_only.csv"


def generate_bootstrap_test_dataset(output_path: Path = BOOTSTRAP_DATASET_PATH, seed: int = 42) -> Path:
    """Membuat dataset uji coba sementara (320 baris) HANYA untuk memverifikasi kode & dashboard.

    PERINGATAN: Sesuai Guideline Stage 3 hal. 3, dataset ini BUKAN untuk dikumpulkan!
    Wajib ganti dengan rekaman sensor fisik REAL di `ml/data/dataset_focuslamp_stage3.csv`.
    """
    rng = np.random.default_rng(seed)
    rows: list[dict[str, Any]] = []
    n_per_class = 80

    # 1. OPTIMAL_FOCUS: duduk stabil (~45-68 cm), std rendah, cahaya cukup (>= 35%), HP di dock
    for _ in range(n_per_class):
        dist = float(np.clip(rng.normal(55.0, 6.0), 35.0, 75.0))
        std = float(np.clip(rng.normal(1.2, 0.5), 0.1, 3.0))
        light_pct = int(np.clip(rng.normal(68.0, 14.0), 38, 98))
        light_raw = int(round((100 - light_pct) * 4095 / 100))
        rows.append(
            {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "distance_cm": round(dist, 2),
                "distance_std": round(std, 2),
                "distance_delta": round(dist - 55.0, 2),
                "light_raw": light_raw,
                "light_pct": light_pct,
                "dock": 1,
                "label": "OPTIMAL_FOCUS",
            }
        )

    # 2. LOW_LIGHT_RISK: duduk stabil, HP di dock, tetapi ruangan terlalu gelap (< 32%)
    for _ in range(n_per_class):
        dist = float(np.clip(rng.normal(54.0, 6.5), 35.0, 75.0))
        std = float(np.clip(rng.normal(1.3, 0.55), 0.1, 3.2))
        light_pct = int(np.clip(rng.normal(15.0, 7.0), 2, 30))
        light_raw = int(round((100 - light_pct) * 4095 / 100))
        rows.append(
            {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "distance_cm": round(dist, 2),
                "distance_std": round(std, 2),
                "distance_delta": round(dist - 55.0, 2),
                "light_raw": light_raw,
                "light_pct": light_pct,
                "dock": 1,
                "label": "LOW_LIGHT_RISK",
            }
        )

    # 3. DISTRACTED: gelisah (std tinggi >= 5) atau HP diangkat dari dock (dock = 0) saat masih di meja
    for i in range(n_per_class):
        lifted = i % 2 == 0
        dist = float(np.clip(rng.normal(62.0, 12.0), 32.0, 92.0))
        std = float(np.clip(rng.normal(9.5 if not lifted else 4.5, 3.0), 2.5, 22.0))
        light_pct = int(np.clip(rng.normal(55.0, 22.0), 10, 95))
        light_raw = int(round((100 - light_pct) * 4095 / 100))
        rows.append(
            {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "distance_cm": round(dist, 2),
                "distance_std": round(std, 2),
                "distance_delta": round(dist - 55.0, 2),
                "light_raw": light_raw,
                "light_pct": light_pct,
                "dock": 0 if lifted else 1,
                "label": "DISTRACTED",
            }
        )

    # 4. AWAY: pengguna meninggalkan meja (jarak > 105 cm)
    for _ in range(n_per_class):
        dist = float(np.clip(rng.normal(165.0, 35.0), 105.0, 250.0))
        std = float(np.clip(rng.normal(3.0, 2.2), 0.1, 12.0))
        light_pct = int(np.clip(rng.normal(50.0, 25.0), 5, 95))
        light_raw = int(round((100 - light_pct) * 4095 / 100))
        rows.append(
            {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "distance_cm": round(dist, 2),
                "distance_std": round(std, 2),
                "distance_delta": round(dist - 55.0, 2),
                "light_raw": light_raw,
                "light_pct": light_pct,
                "dock": int(rng.choice([0, 1], p=[0.35, 0.65])),
                "label": "AWAY",
            }
        )

    # Beri take_id per 20 baris (4 take per kelas) agar alur split per take ikut teruji
    per_label_idx: dict[str, int] = {}
    for r in rows:
        i = per_label_idx.get(r["label"], 0)
        per_label_idx[r["label"]] = i + 1
        r["take_id"] = f"{r['label']}-T{i // 20 + 1:02d}"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    df_out = pd.DataFrame(rows)
    cols = ["timestamp_utc", "take_id"] + [c for c in df_out.columns if c not in ("timestamp_utc", "take_id")]
    df_out[cols].to_csv(output_path, index=False)
    return output_path


def load_and_clean_dataset(csv_path: Path) -> pd.DataFrame:
    """Tahap Clean & Validasi sesuai Guideline Stage 3."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset tidak ditemukan: {csv_path}")

    df = pd.read_csv(csv_path)
    missing_cols = [c for c in FEATURE_COLS + [LABEL_COL] if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Kolom wajib hilang di CSV: {missing_cols}")

    # 1. Konversi numerik & buang baris NaN / label tidak valid
    for col in FEATURE_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df[LABEL_COL] = df[LABEL_COL].astype(str).str.strip()
    if GROUP_COL in df.columns:
        df[GROUP_COL] = df[GROUP_COL].astype(str).str.strip().replace({"": np.nan, "nan": np.nan})
    df = df.dropna(subset=FEATURE_COLS + [LABEL_COL]).copy()
    # Buang baris duplikat persis (sensor macet / baris terkirim dua kali)
    df = df.drop_duplicates(subset=FEATURE_COLS + [LABEL_COL] + ([GROUP_COL] if GROUP_COL in df.columns else []))
    df = df[df[LABEL_COL].isin(VALID_CLASSES)].copy()

    # 2. Filter rentang fisik wajar & buang glitch hardware HC-SR04 (label-agnostic)
    df = df[
        (df["distance_cm"] >= HCSR04_MIN_VALID_CM)
        & (df["distance_cm"] < HCSR04_TIMEOUT_CM)
        & (df["distance_std"].between(0.0, MAX_VALID_DISTANCE_STD))
        & (df["distance_delta"].between(-200.0, 400.0))
        & (df["light_pct"].between(0, 100))
        & (df["dock"].isin([0, 1]))
    ].reset_index(drop=True)

    # 3. Cek syarat minimal Guideline Stage 3 (>= 150 baris & >= 3 kelas)
    n_rows = len(df)
    n_classes = df[LABEL_COL].nunique()
    if n_rows < MIN_REQUIRED_ROWS:
        raise ValueError(
            f"Jumlah data bersih hanya {n_rows} baris; Guideline Stage 3 mensyaratkan minimal {MIN_REQUIRED_ROWS} baris."
        )
    if n_classes < 3:
        raise ValueError(
            f"Jumlah kelas hanya {n_classes}; Guideline Stage 3 mensyaratkan minimal 3 kelas."
        )
    return df


def split_train_test(
    df: pd.DataFrame, test_size: float = 0.2, random_state: int = 42
) -> tuple[np.ndarray, np.ndarray, str, Any]:
    """Bagi data latih/uji. Utamakan split PER TAKE; jatuh ke split acak bila take_id tidak ada.

    Mengembalikan (index_train, index_test, keterangan_metode, objek_cv_untuk_cross_validation).
    """
    y = df[LABEL_COL].to_numpy()
    if GROUP_COL in df.columns and df[GROUP_COL].notna().all():
        takes_per_class = df.groupby(LABEL_COL)[GROUP_COL].nunique()
        min_takes = int(takes_per_class.min())
        if min_takes >= 2:
            groups = df[GROUP_COL].to_numpy()
            n_splits = max(2, min(5, min_takes, int(round(1 / test_size))))
            sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
            best: tuple[np.ndarray, np.ndarray] | None = None
            best_gap = 1e9
            for tr_idx, te_idx in sgkf.split(df, y, groups):
                if len(set(y[te_idx])) < len(set(y)):
                    continue  # pastikan semua kelas ada di data uji
                gap = abs(len(te_idx) / len(df) - test_size)
                if gap < best_gap:
                    best, best_gap = (tr_idx, te_idx), gap
            if best is not None:
                method = (
                    f"per take (StratifiedGroupKFold, {df[GROUP_COL].nunique()} take, "
                    f"min {min_takes} take/kelas) - tidak ada rekaman yang muncul di train dan test sekaligus"
                )
                return best[0], best[1], method, ("group", n_splits, groups)

    idx = np.arange(len(df))
    tr_idx, te_idx = train_test_split(idx, test_size=test_size, stratify=y, random_state=random_state)
    method = (
        "acak per baris (Stratified 80/20) - PERHATIAN: dataset belum punya take_id atau take per kelas < 2, "
        "akurasi bisa terlihat lebih tinggi dari kenyataan"
    )
    return tr_idx, te_idx, method, ("stratified", 5, None)


MODEL_NAME = "RandomForest"
RF_PARAMS = {
    "n_estimators": 150,        # jumlah pohon keputusan
    "max_depth": 3,             # kedalaman dangkal agar tidak menghafal ciri unik tiap take
    "min_samples_leaf": 10,     # tiap ujung pohon minimal berisi 10 baris agar generalisasi stabil
    "max_features": "sqrt",     # acak subset fitur tiap split untuk mengurangi overfitting
    "max_samples": 0.6,         # subsampling 60% baris per pohon agar pohon tidak terlalu seragam antar take
    "class_weight": "balanced", # kelas yang datanya sedikit tetap diperhatikan
}


def build_model(random_state: int = 42) -> Pipeline:
    """Model utama FocusLamp: Random Forest (satu-satunya algoritma yang dipakai).

    Tetap menerima input 5 kolom FEATURE_COLS agar kompatibel dengan dashboard & notebook,
    lalu memilih 4 fitur stabil (tanpa distance_delta yang rentan drift baseline) di dalam Pipeline.
    """
    preprocess = ColumnTransformer(
        transformers=[("sensor", StandardScaler(), MODEL_FEATURE_INDICES)],
        remainder="drop",
    )
    return Pipeline(
        steps=[
            ("preprocess", preprocess),
            ("classifier", RandomForestClassifier(**RF_PARAMS, random_state=random_state)),
        ]
    )


def save_confusion_matrix_png(cm: np.ndarray, labels: list[str], output_path: Path, model_name: str) -> bool:
    """Simpan gambar Confusion Matrix resolusi tinggi ke folder artefak."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False

    fig, ax = plt.subplots(figsize=(6.8, 5.6))
    im = ax.imshow(cm, interpolation="nearest", cmap="Blues")
    ax.figure.colorbar(im, ax=ax)
    ax.set(
        xticks=np.arange(len(labels)),
        yticks=np.arange(len(labels)),
        xticklabels=labels,
        yticklabels=labels,
        title=f"Confusion Matrix — {model_name} (FocusLamp Stage 3)",
        ylabel="Label Aktual",
        xlabel="Label Prediksi",
    )
    plt.setp(ax.get_xticklabels(), rotation=22, ha="right", rotation_mode="anchor")
    thresh = cm.max() / 2.0 if cm.size else 0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(
                j,
                i,
                format(int(cm[i, j]), "d"),
                ha="center",
                va="center",
                color="white" if cm[i, j] > thresh else "#22304F",
                fontsize=11,
                fontweight="bold",
            )
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=160)
    plt.close(fig)
    return True


def save_feature_importance_png(importance: dict[str, float], output_path: Path, suffix: str = "") -> bool:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False
    items = sorted(importance.items(), key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(6.8, 3.8))
    ax.barh([k for k, _ in items], [v for _, v in items], color="#3B6FD8")
    ax.set_xlabel("Penurunan F1 bila fitur diacak (makin besar = makin penting)")
    ax.set_title("Fitur Paling Berpengaruh (Permutation Importance, data uji)" + suffix)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=160)
    plt.close(fig)
    return True


def save_class_distribution_png(df: pd.DataFrame, output_path: Path, suffix: str = "") -> bool:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False
    counts = df[LABEL_COL].value_counts().reindex([c for c in VALID_CLASSES if c in set(df[LABEL_COL])])
    fig, ax = plt.subplots(figsize=(6.8, 3.6))
    bars = ax.bar(counts.index, counts.values, color="#3B6FD8")
    ax.bar_label(bars)
    title = "Jumlah Baris Dataset per Kelas" + suffix
    if GROUP_COL in df.columns:
        takes = df.groupby(LABEL_COL)[GROUP_COL].nunique().reindex(counts.index)
        ax.set_xticks(range(len(counts)))
        ax.set_xticklabels([f"{c}\n({int(takes[c])} take)" for c in counts.index], fontsize=8)
    ax.set_title(title)
    ax.set_ylabel("Baris")
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=160)
    plt.close(fig)
    return True


def train_and_evaluate(
    csv_path: Path,
    artifacts_dir: Path = ARTIFACTS_DIR,
    is_real_sensor_data: bool = True,
    test_size: float = 0.2,
    random_state: int = 42,
) -> dict[str, Any]:
    """Jalankan pipeline lengkap training, evaluasi 4 metrik, dan penyimpanan artefak."""
    df = load_and_clean_dataset(csv_path)
    present_labels = [c for c in VALID_CLASSES if c in set(df[LABEL_COL].unique())]

    X = df[FEATURE_COLS]
    y = df[LABEL_COL]
    tr_idx, te_idx, split_method, cv_info = split_train_test(df, test_size=test_size, random_state=random_state)
    X_train, X_test = X.iloc[tr_idx], X.iloc[te_idx]
    y_train, y_test = y.iloc[tr_idx], y.iloc[te_idx]

    model = build_model(random_state=random_state)
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    # Validasi silang (cross-validation): seberapa stabil hasilnya di beberapa pembagian data
    from sklearn.base import clone

    cv_kind, cv_splits, cv_groups = cv_info
    if cv_kind == "group":
        cv = StratifiedGroupKFold(n_splits=cv_splits, shuffle=True, random_state=random_state)
        cv_scores = cross_val_score(clone(model), X, y, groups=cv_groups, cv=cv, scoring="f1_macro")
    else:
        cv = StratifiedKFold(n_splits=cv_splits, shuffle=True, random_state=random_state)
        cv_scores = cross_val_score(clone(model), X, y, cv=cv, scoring="f1_macro")

    # Fitur paling berpengaruh: seberapa turun F1 jika satu fitur diacak (dihitung di data uji)
    perm = permutation_importance(
        model, X_test, y_test, scoring="f1_macro", n_repeats=15, random_state=random_state
    )
    feature_importance = {
        col: round(float(val), 4) for col, val in zip(FEATURE_COLS, perm.importances_mean)
    }

    cm = confusion_matrix(y_test, y_pred, labels=present_labels)
    report_dict = classification_report(
        y_test, y_pred, labels=present_labels, output_dict=True, zero_division=0
    )

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    model_path = artifacts_dir / "focus_classifier.joblib"
    metrics_path = artifacts_dir / "metrics.json"
    cm_png_path = artifacts_dir / "confusion_matrix.png"
    ei_csv_path = artifacts_dir / "edge_impulse_upload.csv"
    fi_png_path = artifacts_dir / "feature_importance.png"
    dist_png_path = artifacts_dir / "class_distribution.png"

    joblib.dump(
        {
            "model": model,
            "model_name": MODEL_NAME,
            "feature_cols": FEATURE_COLS,
            "classes": present_labels,
            "is_real_sensor_data": is_real_sensor_data,
        },
        model_path,
    )

    # Ekspor CSV bersih siap upload ke Edge Impulse (fitur + label).
    # Selain file lengkap, data juga dipisah PER TAKE (pembagian yang sama dengan model di atas),
    # supaya akurasi di Edge Impulse jujur: tidak ada "kembaran" baris yang bocor dari latih ke uji.
    ei_cols = FEATURE_COLS + [LABEL_COL]
    df[ei_cols].to_csv(ei_csv_path, index=False)
    df[ei_cols].iloc[tr_idx].to_csv(artifacts_dir / "edge_impulse_train.csv", index=False)
    df[ei_cols].iloc[te_idx].to_csv(artifacts_dir / "edge_impulse_test.csv", index=False)
    # Tandai gambar dari data uji coba agar tidak tertukar dengan hasil data asli
    dummy_tag = "" if is_real_sensor_data else " [DATA DUMMY]"
    cm_saved = save_confusion_matrix_png(cm, present_labels, cm_png_path, MODEL_NAME + dummy_tag)
    fi_saved = save_feature_importance_png(feature_importance, fi_png_path, dummy_tag)
    dist_saved = save_class_distribution_png(df, dist_png_path, dummy_tag)

    metrics_payload: dict[str, Any] = {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset_path": str(csv_path.name),
        "is_real_sensor_data": is_real_sensor_data,
        "total_rows": int(len(df)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "split_method": split_method,
        "n_takes": int(df[GROUP_COL].nunique()) if GROUP_COL in df.columns else 0,
        "takes_per_class": (
            {k: int(v) for k, v in df.groupby(LABEL_COL)[GROUP_COL].nunique().items()}
            if GROUP_COL in df.columns
            else {}
        ),
        "feature_cols": FEATURE_COLS,
        "labels": present_labels,
        "class_distribution": {k: int(v) for k, v in df[LABEL_COL].value_counts().items()},
        "model_name": MODEL_NAME,
        "best_model": MODEL_NAME,  # nama kunci lama, dipertahankan agar dashboard/kode lama tetap terbaca
        "model_params": RF_PARAMS,
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "precision_macro": round(float(precision_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "recall_macro": round(float(recall_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "f1_macro": round(float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "confusion_matrix": cm.tolist(),
        "classification_report": report_dict,
        "cv_f1_macro_mean": round(float(cv_scores.mean()), 4),
        "cv_f1_macro_std": round(float(cv_scores.std()), 4),
        "cv_folds": int(len(cv_scores)),
        "feature_importance": feature_importance,
        "confusion_matrix_png": str(cm_png_path.name) if cm_saved else None,
        "feature_importance_png": str(fi_png_path.name) if fi_saved else None,
        "class_distribution_png": str(dist_png_path.name) if dist_saved else None,
        "edge_impulse_csv": str(ei_csv_path.name),
        "edge_impulse_train_csv": "edge_impulse_train.csv",
        "edge_impulse_test_csv": "edge_impulse_test.csv",
    }

    metrics_path.write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")
    return metrics_payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Training & evaluasi model ML 4-kelas FocusLamp Stage 3")
    parser.add_argument("--data", type=Path, default=REAL_DATASET_PATH, help="Path dataset CSV berlabel")
    parser.add_argument(
        "--bootstrap-test-only",
        action="store_true",
        help="Buat & uji pipeline dengan data test sementara (BUKAN untuk pengumpulan Stage 3)",
    )
    args = parser.parse_args()

    if args.bootstrap_test_only:
        csv_path = generate_bootstrap_test_dataset()
        is_real = False
        print(f"[PERINGATAN] Memakai dataset uji sementara: {csv_path}")
        print("[PERINGATAN] Sebelum submit Stage 3, WAJIB rekam data REAL sensor dengan ml/collect_dataset.py!")
    else:
        csv_path = args.data
        is_real = True

    metrics = train_and_evaluate(csv_path, is_real_sensor_data=is_real)
    print("\n=== Hasil Training & Evaluasi Model FocusLamp Stage 3 ===")
    print(f"  Dataset         : {metrics['dataset_path']} ({metrics['total_rows']} baris, real={metrics['is_real_sensor_data']})")
    print(f"  Model           : Random Forest ({metrics['model_params']['n_estimators']} pohon)")
    print(f"  Accuracy        : {metrics['accuracy'] * 100:.2f}%")
    print(f"  Precision Macro : {metrics['precision_macro'] * 100:.2f}%")
    print(f"  Recall Macro    : {metrics['recall_macro'] * 100:.2f}%")
    print(f"  F1-Score Macro  : {metrics['f1_macro'] * 100:.2f}%")
    print(
        f"  Cross-Validation: F1 {metrics['cv_f1_macro_mean'] * 100:.2f}% "
        f"(+- {metrics['cv_f1_macro_std'] * 100:.2f}%, {metrics['cv_folds']} lipatan)"
    )
    print(f"  Metode split    : {metrics['split_method']}")
    top = sorted(metrics["feature_importance"].items(), key=lambda kv: kv[1], reverse=True)
    print("  Fitur terpenting: " + ", ".join(f"{k} ({v:.3f})" for k, v in top[:3]))
    print(f"  Artefak tersimpan di: {ARTIFACTS_DIR}")


if __name__ == "__main__":
    main()
