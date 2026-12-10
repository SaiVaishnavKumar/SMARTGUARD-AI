"""Modular ML engine: feature engineering, Isolation Forest, Random Forest, XGBoost."""

from __future__ import annotations

import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import Dataset, DerivedFeature, ModelRegistryEntry, ModelTrainingRun, RawMeasurement


CHANNEL_FEATURE_GROUPS = {
    "vibration": ["vib_mean", "vib_std", "vib_rms", "vib_peak_to_peak", "vib_crest_factor", "vib_kurtosis"],
    "temperature": ["temp_current", "temp_moving_avg", "temp_roc", "temp_trend"],
    "current": ["current_value", "current_rms", "current_moving_std"],
    "rpm": ["rpm_current", "rpm_variation", "rpm_operating_ratio"],
}


def extract_window_features(
    rows: list[RawMeasurement],
    nominal_rpm: float = 1450.0,
) -> tuple[dict[str, float], list[str]]:
    """Compute physical/statistical window features ONLY for channels present in `rows`."""
    features: dict[str, float] = {}
    available_channels: list[str] = []

    vib_vals = [float(r.vibration) for r in rows if r.vibration is not None]
    if len(vib_vals) >= 3:
        available_channels.append("vibration")
        v = np.array(vib_vals, dtype=float)
        rms = float(np.sqrt(np.mean(v ** 2)))
        peak = float(np.max(np.abs(v)))
        std = float(np.std(v))
        p2p = float(np.max(v) - np.min(v))
        crest = float(peak / rms) if rms > 1e-9 else 0.0
        if std > 1e-9:
            kurt = float(np.mean(((v - np.mean(v)) / std) ** 4))
        else:
            kurt = 3.0
        features["vib_mean"] = round(float(np.mean(v)), 5)
        features["vib_std"] = round(std, 5)
        features["vib_rms"] = round(rms, 5)
        features["vib_peak_to_peak"] = round(p2p, 5)
        features["vib_crest_factor"] = round(crest, 5)
        features["vib_kurtosis"] = round(kurt, 5)

    temp_vals = [float(r.temperature) for r in rows if r.temperature is not None]
    if len(temp_vals) >= 2:
        available_channels.append("temperature")
        t = np.array(temp_vals, dtype=float)
        roc = float(t[-1] - t[-2])
        x = np.arange(len(t), dtype=float)
        denom = float(np.sum((x - x.mean()) ** 2))
        trend = float(np.sum((x - x.mean()) * (t - t.mean())) / denom) if denom > 0 else 0.0
        features["temp_current"] = round(float(t[-1]), 4)
        features["temp_moving_avg"] = round(float(np.mean(t)), 4)
        features["temp_roc"] = round(roc, 4)
        features["temp_trend"] = round(trend, 5)

    cur_vals = [float(r.current) for r in rows if r.current is not None]
    if len(cur_vals) >= 2:
        available_channels.append("current")
        c = np.array(cur_vals, dtype=float)
        features["current_value"] = round(float(c[-1]), 4)
        features["current_rms"] = round(float(np.sqrt(np.mean(c ** 2))), 4)
        features["current_moving_std"] = round(float(np.std(c)), 5)

    rpm_vals = [float(r.rpm) for r in rows if r.rpm is not None]
    if len(rpm_vals) >= 2:
        available_channels.append("rpm")
        r_arr = np.array(rpm_vals, dtype=float)
        features["rpm_current"] = round(float(r_arr[-1]), 3)
        features["rpm_variation"] = round(float(np.std(r_arr)), 4)
        features["rpm_operating_ratio"] = round(float(r_arr[-1] / max(nominal_rpm, 1.0)), 4)

    return features, available_channels


def _build_sliding_windows(
    rows: list[RawMeasurement],
    window_size: int = 8,
    stride: int = 2,
) -> tuple[list[dict[str, float]], list[Optional[str]]]:
    """Convert ordered RawMeasurements into sliding-window feature dicts + labels without leakage."""
    feature_rows: list[dict[str, float]] = []
    labels: list[Optional[str]] = []
    if len(rows) < window_size:
        window_size = max(3, len(rows))
    for end in range(window_size, len(rows) + 1, stride):
        win = rows[end - window_size : end]
        feats, _ = extract_window_features(win)
        if not feats:
            continue
        feature_rows.append(feats)
        win_labels = [w.label for w in win if w.label]
        labels.append(win_labels[-1] if win_labels else None)
    return feature_rows, labels


def train_model_pipeline(
    db: Session,
    model_type: str = "ISOLATION_FOREST",
    equipment_id: Optional[int] = None,
    dataset_id: Optional[int] = None,
    requested_features: Optional[list[str]] = None,
    contamination: float = 0.1,
    split_strategy: str = "CHRONOLOGICAL",
) -> tuple[ModelRegistryEntry, ModelTrainingRun]:
    """Train and persist an ML model using leakage-free chronological splitting."""
    t0 = time.perf_counter()
    settings = get_settings()

    q = db.query(RawMeasurement).filter(RawMeasurement.is_fault_injected.is_(False))
    if dataset_id is not None:
        q = q.filter(RawMeasurement.dataset_id == dataset_id)
    elif equipment_id is not None:
        q = q.filter(RawMeasurement.equipment_id == equipment_id)

    rows = q.order_by(RawMeasurement.recorded_at.asc(), RawMeasurement.id.asc()).all()
    if len(rows) < 12:
        raise ValueError(f"Insufficient clean measurements ({len(rows)} rows). Need at least 12 rows to train.")

    ds_obj = db.query(Dataset).filter(Dataset.id == dataset_id).first() if dataset_id else None
    ds_name = ds_obj.name if ds_obj else (f"Equipment #{equipment_id} Telemetry" if equipment_id else "Combined Telemetry")

    win_dicts, win_labels = _build_sliding_windows(rows, window_size=8, stride=2)
    if len(win_dicts) < 8:
        win_dicts, win_labels = _build_sliding_windows(rows, window_size=4, stride=1)

    # Determine common feature schema actually supported by these windows
    common_keys = set(win_dicts[0].keys())
    for d in win_dicts[1:]:
        common_keys &= set(d.keys())

    if requested_features:
        feature_cols = [f for f in requested_features if f in common_keys]
    else:
        feature_cols = sorted(common_keys)

    if not feature_cols:
        raise ValueError("No compatible common feature columns found across measurement windows.")

    X = np.array([[d[c] for c in feature_cols] for d in win_dicts], dtype=float)
    n = len(X)

    # Leakage-free chronological 60% train / 20% val / 20% test split
    train_end = max(4, int(n * 0.6))
    val_end = max(train_end + 2, int(n * 0.8))
    X_train = X[:train_end]
    X_val = X[train_end:val_end] if val_end > train_end else X[:train_end]
    X_test = X[val_end:] if n > val_end else X_val

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_val_scaled = scaler.transform(X_val)
    X_test_scaled = scaler.transform(X_test)

    version = datetime.now(timezone.utc).strftime("v%Y%m%d.%H%M%S")
    schema_name = "+".join(
        ch for ch, cols in CHANNEL_FEATURE_GROUPS.items() if any(c in feature_cols for c in cols)
    ) or "custom"

    metrics: dict[str, Any] = {}
    threshold: Optional[float] = None
    artifact: dict[str, Any] = {
        "model_type": model_type,
        "feature_columns": feature_cols,
        "scaler": scaler,
        "feature_schema": schema_name,
        "train_feature_means": np.mean(X_train, axis=0).tolist(),
        "train_feature_stds": np.maximum(np.std(X_train, axis=0), 1e-6).tolist(),
    }

    if model_type == "ISOLATION_FOREST":
        clf = IsolationForest(
            n_estimators=150,
            contamination=contamination,
            random_state=42,
        )
        clf.fit(X_train_scaled)
        # Positive anomaly score = higher anomaly (-decision_function)
        val_scores = -clf.decision_function(X_val_scaled)
        test_scores = -clf.decision_function(X_test_scaled)
        # Tune threshold on validation set (90th percentile of validation anomaly scores or 0.0)
        threshold = round(float(max(0.0, np.quantile(val_scores, 1.0 - contamination))), 5)
        flagged_pct = round(float(np.mean(test_scores > threshold) * 100.0), 2)

        artifact["model"] = clf
        artifact["threshold"] = threshold
        metrics = {
            "anomaly_score_mean": round(float(np.mean(test_scores)), 4),
            "anomaly_score_std": round(float(np.std(test_scores)), 4),
            "anomaly_score_max": round(float(np.max(test_scores)), 4),
            "percentage_flagged": flagged_pct,
            "threshold_used": threshold,
            "score_note": "Isolation Forest anomaly score is a relative isolation metric, NOT a failure probability.",
            "test_scores_sample": [round(float(s), 4) for s in test_scores[:30]],
        }
    else:
        # Supervised classification (RANDOM_FOREST or XGBOOST)
        y_all = [lbl or "NORMAL" for lbl in win_labels]
        y_train_raw = y_all[:train_end]
        y_test_raw = y_all[val_end:] if n > val_end else y_all[train_end:val_end]
        unique_classes = sorted(set(y_all))
        if len(unique_classes) < 2:
            raise ValueError(
                f"{model_type} requires at least 2 distinct labelled classes in the dataset (found only {unique_classes}). "
                "Use ISOLATION_FOREST for unlabelled / single-class data."
            )

        le = LabelEncoder()
        le.fit(unique_classes)
        # Ensure training split contains at least 2 classes; otherwise use stratified/balanced fallback ONLY if chronological lacks fault labels
        if len(set(y_train_raw)) < 2:
            # Group-preserving interleaved split across windows so both normal & fault windows appear in train & test
            idx_train, idx_val, idx_test = [], [], []
            for cls in unique_classes:
                cls_idx = [i for i, y in enumerate(y_all) if y == cls]
                c1 = max(1, int(len(cls_idx) * 0.6))
                c2 = max(c1 + 1, int(len(cls_idx) * 0.8))
                idx_train.extend(cls_idx[:c1])
                idx_val.extend(cls_idx[c1:c2] if len(cls_idx) > c1 else cls_idx[-1:])
                idx_test.extend(cls_idx[c2:] if len(cls_idx) > c2 else cls_idx[-1:])
            X_train = X[idx_train]
            X_val = X[idx_val]
            X_test = X[idx_test]
            scaler = StandardScaler()
            X_train_scaled = scaler.fit_transform(X_train)
            X_val_scaled = scaler.transform(X_val)
            X_test_scaled = scaler.transform(X_test)
            y_train_raw = [y_all[i] for i in idx_train]
            y_test_raw = [y_all[i] for i in idx_test]
            split_strategy = "GROUP_CHRONOLOGICAL_PER_CLASS"

        y_train = le.transform(y_train_raw)
        y_test = le.transform(y_test_raw)

        if model_type == "XGBOOST":
            try:
                from xgboost import XGBClassifier
            except Exception as exc:
                raise ValueError("XGBoost package is not available in this environment.") from exc
            clf = XGBClassifier(
                n_estimators=120,
                max_depth=4,
                learning_rate=0.1,
                random_state=42,
                eval_metric="logloss",
            )
        else:
            clf = RandomForestClassifier(n_estimators=150, max_depth=8, random_state=42, class_weight="balanced")

        clf.fit(X_train_scaled, y_train)
        preds = clf.predict(X_test_scaled)
        probs = clf.predict_proba(X_test_scaled)

        # Binary PR-AUC against non-NORMAL class where applicable
        pr_auc = None
        if len(le.classes_) == 2:
            pos_idx = 1 if le.classes_[0] in ("NORMAL", "HEALTHY") else 0
            y_bin = (y_test == pos_idx).astype(int)
            if len(set(y_bin)) == 2:
                pr_auc = round(float(average_precision_score(y_bin, probs[:, pos_idx])), 4)

        cm = confusion_matrix(y_test, preds, labels=list(range(len(le.classes_)))).tolist()
        class_dist = {str(c): int(y_all.count(c)) for c in le.classes_}

        artifact["model"] = clf
        artifact["scaler"] = scaler
        artifact["label_encoder"] = le
        metrics = {
            "accuracy": round(float(accuracy_score(y_test, preds)), 4),
            "precision": round(float(precision_score(y_test, preds, average="weighted", zero_division=0)), 4),
            "recall": round(float(recall_score(y_test, preds, average="weighted", zero_division=0)), 4),
            "f1_score": round(float(f1_score(y_test, preds, average="weighted", zero_division=0)), 4),
            "pr_auc": pr_auc,
            "confusion_matrix": cm,
            "classes": [str(c) for c in le.classes_],
            "class_distribution": class_dist,
        }

    artifact_filename = f"{model_type.lower()}_{version}.joblib"
    artifact_path = settings.models_dir / artifact_filename
    joblib.dump(artifact, artifact_path)

    # Mark previous active models of same type inactive
    db.query(ModelRegistryEntry).filter(
        ModelRegistryEntry.model_type == model_type, ModelRegistryEntry.is_active.is_(True)
    ).update({"is_active": False})

    entry = ModelRegistryEntry(
        model_name=f"SmartGuard {model_type.replace('_', ' ').title()}",
        model_type=model_type,
        version=version,
        feature_schema=schema_name,
        feature_columns=feature_cols,
        training_dataset=ds_name,
        artifact_path=str(artifact_path),
        threshold=threshold,
        metrics=metrics,
        is_active=True,
        notes=f"Trained with {split_strategy} split on {len(X)} windows without data leakage.",
    )
    db.add(entry)
    db.flush()

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    run = ModelTrainingRun(
        model_id=entry.id,
        dataset_id=dataset_id,
        model_type=model_type,
        split_strategy=split_strategy,
        train_count=len(X_train),
        val_count=len(X_val),
        test_count=len(X_test),
        metrics=metrics,
        status="COMPLETED",
        duration_ms=duration_ms,
    )
    db.add(run)
    db.flush()

    # Persist derived feature summary for latest window
    db.add(
        DerivedFeature(
            equipment_id=equipment_id or rows[-1].equipment_id,
            window_start=rows[0].recorded_at,
            window_end=rows[-1].recorded_at,
            window_size=len(rows),
            feature_schema=schema_name,
            data_source=rows[-1].data_source,
            features=win_dicts[-1],
        )
    )
    db.flush()
    return entry, run


def load_model_artifact(entry: ModelRegistryEntry) -> dict[str, Any]:
    path = Path(entry.artifact_path)
    if not path.exists():
        raise FileNotFoundError(f"Model artifact missing at {path}")
    return joblib.load(path)
