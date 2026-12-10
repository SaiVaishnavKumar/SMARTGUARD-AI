"""Trust-Gated Decision Engine and Explainable AI (SHAP) service."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
from sqlalchemy.orm import Session

from app.ml.engine import CHANNEL_FEATURE_GROUPS, extract_window_features, load_model_artifact
from app.models.entities import (
    Alert,
    DiagnosticEvent,
    Equipment,
    ModelRegistryEntry,
    Prediction,
    RawMeasurement,
    SensorDefinition,
)
from app.sensor_trust.engine import assess_equipment_trust

CAUSATION_DISCLAIMER = (
    "Explainability Disclaimer: Feature contributions reflect statistical attribution inside the ML model "
    "and do NOT confirm physical mechanical damage without human inspection."
)


def _compute_explanations(
    artifact: dict[str, Any],
    feature_vector: np.ndarray,
    feature_cols: list[str],
    feature_dict: dict[str, float],
) -> dict[str, Any]:
    """Compute SHAP feature contributions where compatible, with standardized deviation fallback."""
    scaler = artifact["scaler"]
    model = artifact["model"]
    model_type = artifact["model_type"]
    X_scaled = scaler.transform(feature_vector.reshape(1, -1))

    contributions: dict[str, float] = {}
    method = "StandardizedFeatureDeviation"

    try:
        import shap
        explainer = shap.TreeExplainer(model)
        shap_vals = explainer.shap_values(X_scaled)
        if isinstance(shap_vals, list):
            # For binary/multi-class RF, pick positive/predicted class vector
            vec = np.asarray(shap_vals[-1])[0]
        else:
            arr = np.asarray(shap_vals)
            if arr.ndim == 3:
                pred_idx = int(np.argmax(model.predict_proba(X_scaled)[0])) if hasattr(model, "predict_proba") else 0
                vec = arr[0, :, pred_idx]
            elif arr.ndim == 2:
                vec = arr[0]
            else:
                vec = arr
        for col, val in zip(feature_cols, vec):
            contributions[col] = round(float(val), 5)
        method = f"SHAP TreeExplainer ({model_type})"
    except Exception:
        contributions = {}

    if not contributions:
        means = np.array(artifact.get("train_feature_means", np.zeros(len(feature_cols))), dtype=float)
        stds = np.array(artifact.get("train_feature_stds", np.ones(len(feature_cols))), dtype=float)
        z = (feature_vector - means) / np.maximum(stds, 1e-6)
        for col, val in zip(feature_cols, z):
            contributions[col] = round(float(val), 4)

    ranked = sorted(
        [
            {
                "feature": k,
                "contribution": v,
                "abs_contribution": round(abs(v), 5),
                "feature_value": feature_dict.get(k),
            }
            for k, v in contributions.items()
        ],
        key=lambda item: item["abs_contribution"],
        reverse=True,
    )

    return {
        "method": method,
        "contributions": contributions,
        "ranked_features": ranked,
        "causation_disclaimer": CAUSATION_DISCLAIMER,
    }


def _evaluate_thresholds(
    latest_row: Optional[RawMeasurement],
    sensors: list[SensorDefinition],
) -> tuple[str, list[str]]:
    if not latest_row:
        return "INSUFFICIENT_EVIDENCE", ["No measurements available"]
    breaches: list[str] = []
    critical_breach = False
    for s in sensors:
        val = getattr(latest_row, s.channel_name, None)
        if val is None:
            continue
        if s.critical_threshold is not None and val >= s.critical_threshold:
            critical_breach = True
            breaches.append(f"{s.display_name}={val} {s.unit} >= critical {s.critical_threshold} {s.unit}")
        elif s.warning_threshold is not None and val >= s.warning_threshold:
            breaches.append(f"{s.display_name}={val} {s.unit} >= warning {s.warning_threshold} {s.unit}")
        elif val < s.min_expected or val > s.max_expected:
            breaches.append(f"{s.display_name}={val} {s.unit} outside [{s.min_expected}, {s.max_expected}]")
    if critical_breach:
        return "CRITICAL", breaches
    if breaches:
        return "WARNING", breaches
    return "NORMAL", []


def run_diagnostic_pipeline(
    db: Session,
    equipment: Equipment,
    policy_mode: str = "TRUST_GATED_ML",
    window_size: int = 20,
    model_id: Optional[int] = None,
    create_alerts: bool = True,
) -> dict[str, Any]:
    """Execute THRESHOLD_ONLY, ML_ONLY, or TRUST_GATED_ML diagnostics with full provenance."""
    t0 = time.perf_counter()

    rows = (
        db.query(RawMeasurement)
        .filter(RawMeasurement.equipment_id == equipment.id)
        .order_by(RawMeasurement.recorded_at.desc(), RawMeasurement.id.desc())
        .limit(window_size)
        .all()
    )
    rows = list(reversed(rows))
    sensors = (
        db.query(SensorDefinition)
        .filter(SensorDefinition.equipment_id == equipment.id, SensorDefinition.is_active.is_(True))
        .all()
    )

    trust_res = assess_equipment_trust(db, equipment, window_size=window_size, persist_events=True)
    overall_trust = trust_res["overall_trust_status"]
    channel_map = {c["sensor_name"]: c for c in trust_res["channels"]}

    unreliable_channels = [c["sensor_name"] for c in trust_res["channels"] if c["quality_status"] == "UNRELIABLE"]
    critical_unreliable = [
        c["sensor_name"]
        for c in trust_res["channels"]
        if c["is_critical"] and c["quality_status"] == "UNRELIABLE"
    ]
    degraded_channels = [c["sensor_name"] for c in trust_res["channels"] if c["quality_status"] == "DEGRADED"]
    fault_reasons = [
        f"{c['display_name']} ({c['quality_status']}): {c['fault_reason']}"
        for c in trust_res["channels"]
        if c["fault_reason"]
    ]

    if len(rows) < 3:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        diag = DiagnosticEvent(
            equipment_id=equipment.id,
            policy_mode=policy_mode,
            outcome="INSUFFICIENT_EVIDENCE",
            distinction_category="INSUFFICIENT_EVIDENCE",
            overall_trust_status=overall_trust,
            missing_channels=[s.channel_name for s in sensors],
            sensor_fault_reasons=fault_reasons or ["Fewer than 3 telemetry samples in window"],
            summary="Insufficient measurement evidence (< 3 samples) to run reliable diagnostics.",
            evidence={"sample_count": len(rows)},
            latency_ms=latency_ms,
        )
        db.add(diag)
        db.flush()
        return {
            "diagnostic": diag,
            "prediction": None,
            "trust_assessment": trust_res,
            "feature_values": {},
            "explanations": {"method": "None", "ranked_features": [], "causation_disclaimer": CAUSATION_DISCLAIMER},
        }

    nominal_rpm = 1450.0
    rpm_def = next((s for s in sensors if s.channel_name == "rpm"), None)
    if rpm_def:
        nominal_rpm = (rpm_def.min_expected + rpm_def.max_expected) * 0.5

    features, available_channels = extract_window_features(rows, nominal_rpm=nominal_rpm)
    missing_channels = [s.channel_name for s in sensors if s.channel_name not in available_channels]
    data_source = rows[-1].data_source
    window_start = rows[0].recorded_at
    window_end = rows[-1].recorded_at

    # Policy 1: THRESHOLD_ONLY
    if policy_mode == "THRESHOLD_ONLY":
        thresh_decision, breaches = _evaluate_thresholds(rows[-1], sensors)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        pred = Prediction(
            equipment_id=equipment.id,
            model_id=None,
            model_version="threshold-rules-v1",
            feature_schema="+".join(available_channels) or "raw",
            data_source=data_source,
            window_start=window_start,
            window_end=window_end,
            window_size=len(rows),
            policy_mode="THRESHOLD_ONLY",
            decision="ANOMALOUS" if thresh_decision in ("WARNING", "CRITICAL") else "NORMAL",
            anomaly_score=None,
            predicted_class=thresh_decision,
            class_scores={},
            sensor_trust_summary={"overall": overall_trust, "channels": {k: v["quality_status"] for k, v in channel_map.items()}},
            feature_contributions={},
            explanation_summary="; ".join(breaches) if breaches else "All readings within static thresholds.",
        )
        db.add(pred)
        db.flush()
        distinction = "GENUINE_MACHINE_ABNORMALITY" if breaches else "NORMAL_OPERATION"
        diag = DiagnosticEvent(
            equipment_id=equipment.id,
            prediction_id=pred.id,
            policy_mode="THRESHOLD_ONLY",
            outcome="MACHINE_ANOMALY" if breaches else "NORMAL",
            distinction_category=distinction,
            overall_trust_status=overall_trust,
            missing_channels=missing_channels,
            sensor_fault_reasons=fault_reasons,
            summary=pred.explanation_summary,
            evidence={"breaches": breaches, "latest_readings": {c: getattr(rows[-1], c, None) for c in ("temperature", "vibration", "rpm", "current")}},
            latency_ms=latency_ms,
        )
        db.add(diag)
        db.flush()
        return {
            "diagnostic": diag,
            "prediction": pred,
            "trust_assessment": trust_res,
            "feature_values": features,
            "explanations": {"method": "StaticThresholdRules", "ranked_features": [], "causation_disclaimer": CAUSATION_DISCLAIMER},
        }

    # Trust Gating Check BEFORE ML when policy_mode == TRUST_GATED_ML
    if policy_mode == "TRUST_GATED_ML" and critical_unreliable:
        # Distinguish communication problem (MISSING_DATA) vs faulty sensor
        has_dropout = any(
            "MISSING_DATA" in channel_map[ch]["detected_fault_types"]
            for ch in critical_unreliable
            if ch in channel_map
        )
        distinction = "COMMUNICATION_PROBLEM" if has_dropout else "FAULTY_SENSOR"
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        pred = Prediction(
            equipment_id=equipment.id,
            model_id=None,
            model_version="trust-gate-v1",
            feature_schema="+".join(available_channels) or "none",
            data_source=data_source,
            window_start=window_start,
            window_end=window_end,
            window_size=len(rows),
            policy_mode="TRUST_GATED_ML",
            decision="ABSTAIN",
            anomaly_score=None,
            predicted_class="ABSTAIN_UNRELIABLE_SENSORS",
            class_scores={},
            sensor_trust_summary={"overall": overall_trust, "unreliable_critical": critical_unreliable},
            feature_contributions={},
            explanation_summary=(
                f"Decision engine ABSTAINED from issuing a machine health failure/normal verdict because critical sensor(s) "
                f"[{', '.join(critical_unreliable)}] are UNRELIABLE. Sensor trust failure is NOT treated as machine failure."
            ),
        )
        db.add(pred)
        db.flush()

        diag = DiagnosticEvent(
            equipment_id=equipment.id,
            prediction_id=pred.id,
            policy_mode="TRUST_GATED_ML",
            outcome="SENSOR_FAULT_ABSTAIN",
            distinction_category=distinction,
            overall_trust_status=overall_trust,
            missing_channels=missing_channels,
            sensor_fault_reasons=fault_reasons,
            summary=pred.explanation_summary,
            evidence={"critical_unreliable": critical_unreliable, "trust_scores": {k: v["trust_score"] for k, v in channel_map.items()}},
            latency_ms=latency_ms,
        )
        db.add(diag)

        # IMPORTANT: Do NOT set health_status to CRITICAL just because a sensor is faulty!
        equipment.trust_status = overall_trust
        if create_alerts:
            db.add(
                Alert(
                    equipment_id=equipment.id,
                    sensor_name=", ".join(critical_unreliable),
                    severity="WARNING",
                    category="COMMUNICATION_FAILURE" if has_dropout else "SENSOR_FAULT",
                    title=f"Sensor Trust Abstention on {equipment.equipment_code}",
                    message=pred.explanation_summary + " Reasons: " + "; ".join(fault_reasons),
                    triggering_measurements={ch: channel_map[ch]["current_reading"] for ch in critical_unreliable if ch in channel_map},
                )
            )
        db.flush()
        return {
            "diagnostic": diag,
            "prediction": pred,
            "trust_assessment": trust_res,
            "feature_values": features,
            "explanations": {
                "method": "TrustGateAbstention",
                "ranked_features": [],
                "causation_disclaimer": CAUSATION_DISCLAIMER,
            },
        }

    # Select compatible active ML model (or specific model_id)
    model_entry: Optional[ModelRegistryEntry] = None
    if model_id is not None:
        model_entry = db.query(ModelRegistryEntry).filter(ModelRegistryEntry.id == model_id).first()
    else:
        candidates = (
            db.query(ModelRegistryEntry)
            .filter(ModelRegistryEntry.is_active.is_(True))
            .order_by(ModelRegistryEntry.created_at.desc())
            .all()
        )
        # Prefer a model whose feature_columns are a subset of available computed features
        for cand in candidates:
            if set(cand.feature_columns).issubset(set(features.keys())):
                model_entry = cand
                break
        if not model_entry and candidates:
            model_entry = candidates[0]

    # If TRUST_GATED_ML and some channels are degraded/non-critical unreliable, check if a compatible model exists on clean channels only
    usable_features = dict(features)
    degraded_mode = bool(degraded_channels or unreliable_channels)
    if policy_mode == "TRUST_GATED_ML" and degraded_mode:
        # Exclude features belonging to unreliable non-critical channels
        for bad_ch in unreliable_channels:
            for f_col in CHANNEL_FEATURE_GROUPS.get(bad_ch, []):
                usable_features.pop(f_col, None)
        # Re-select compatible model using only reliable/degraded features
        if model_entry and not set(model_entry.feature_columns).issubset(set(usable_features.keys())):
            candidates = (
                db.query(ModelRegistryEntry)
                .filter(ModelRegistryEntry.is_active.is_(True))
                .order_by(ModelRegistryEntry.created_at.desc())
                .all()
            )
            compatible = next((c for c in candidates if set(c.feature_columns).issubset(set(usable_features.keys()))), None)
            model_entry = compatible

    if not model_entry or not set(model_entry.feature_columns).issubset(set(usable_features.keys())):
        # Graceful fallback if no trained model matches available channels (or degraded stripped needed features)
        thresh_decision, breaches = _evaluate_thresholds(rows[-1], sensors)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        outcome = "DEGRADED_INFERENCE" if degraded_mode else ("MACHINE_ANOMALY" if breaches else "INSUFFICIENT_EVIDENCE")
        distinction = "GENUINE_MACHINE_ABNORMALITY" if breaches else ("FAULTY_SENSOR" if unreliable_channels else "INSUFFICIENT_EVIDENCE")
        summary = (
            f"Degraded diagnostic mode (missing/unusable channels: {', '.join(missing_channels or unreliable_channels)}). "
            + ("; ".join(breaches) if breaches else "No compatible ML model spans the clean subset of channels.")
        )
        pred = Prediction(
            equipment_id=equipment.id,
            model_id=None,
            model_version="fallback-rules-v1",
            feature_schema="+".join(available_channels) or "partial",
            data_source=data_source,
            window_start=window_start,
            window_end=window_end,
            window_size=len(rows),
            policy_mode=policy_mode,
            decision="DEGRADED" if degraded_mode else ("ANOMALOUS" if breaches else "ABSTAIN"),
            anomaly_score=None,
            predicted_class=thresh_decision,
            class_scores={},
            sensor_trust_summary={"overall": overall_trust, "degraded": degraded_channels, "unreliable": unreliable_channels},
            feature_contributions={},
            explanation_summary=summary,
        )
        db.add(pred)
        db.flush()
        diag = DiagnosticEvent(
            equipment_id=equipment.id,
            prediction_id=pred.id,
            policy_mode=policy_mode,
            outcome=outcome,
            distinction_category=distinction,
            overall_trust_status=overall_trust,
            missing_channels=missing_channels + unreliable_channels,
            sensor_fault_reasons=fault_reasons,
            summary=summary,
            evidence={"available_channels": available_channels, "breaches": breaches},
            latency_ms=latency_ms,
        )
        db.add(diag)
        db.flush()
        return {
            "diagnostic": diag,
            "prediction": pred,
            "trust_assessment": trust_res,
            "feature_values": features,
            "explanations": {"method": "DegradedRuleFallback", "ranked_features": [], "causation_disclaimer": CAUSATION_DISCLAIMER},
        }

    # Run ML inference with the compatible model
    artifact = load_model_artifact(model_entry)
    feature_cols = model_entry.feature_columns
    vec = np.array([usable_features[c] for c in feature_cols], dtype=float)
    X_scaled = artifact["scaler"].transform(vec.reshape(1, -1))
    model = artifact["model"]

    anomaly_score: Optional[float] = None
    predicted_class: Optional[str] = None
    class_scores: dict[str, float] = {}
    is_anomalous = False

    if model_entry.model_type == "ISOLATION_FOREST":
        raw_score = float(-model.decision_function(X_scaled)[0])
        anomaly_score = round(raw_score, 4)
        thresh = model_entry.threshold if model_entry.threshold is not None else 0.0
        is_anomalous = raw_score > thresh
        predicted_class = "ANOMALOUS" if is_anomalous else "NORMAL"
    else:
        le = artifact["label_encoder"]
        probs = model.predict_proba(X_scaled)[0]
        pred_idx = int(np.argmax(probs))
        predicted_class = str(le.inverse_transform([pred_idx])[0])
        class_scores = {str(cls): round(float(p), 4) for cls, p in zip(le.classes_, probs)}
        is_anomalous = predicted_class not in ("NORMAL", "HEALTHY")
        anomaly_score = round(float(1.0 - class_scores.get("NORMAL", class_scores.get("HEALTHY", 0.0))), 4)

    explanations = _compute_explanations(artifact, vec, feature_cols, usable_features)

    if policy_mode == "TRUST_GATED_ML" and degraded_mode:
        decision = "DEGRADED"
        outcome = "DEGRADED_INFERENCE"
        summary = (
            f"Inference marked DEGRADED due to channel quality warnings ({', '.join(degraded_channels or unreliable_channels)}). "
            f"Model {model_entry.model_type} ({model_entry.version}) output: {predicted_class}."
        )
    else:
        decision = "ANOMALOUS" if is_anomalous else "NORMAL"
        outcome = "MACHINE_ANOMALY" if is_anomalous else "NORMAL"
        summary = (
            f"Model {model_entry.model_type} ({model_entry.version}) detected {predicted_class} "
            f"(anomaly score={anomaly_score}, NOT a failure probability)."
        )

    distinction = "GENUINE_MACHINE_ABNORMALITY" if (is_anomalous and overall_trust != "UNRELIABLE") else (
        "FAULTY_SENSOR" if unreliable_channels else "NORMAL_OPERATION"
    )

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    pred = Prediction(
        equipment_id=equipment.id,
        model_id=model_entry.id,
        model_version=model_entry.version,
        feature_schema=model_entry.feature_schema,
        data_source=data_source,
        window_start=window_start,
        window_end=window_end,
        window_size=len(rows),
        policy_mode=policy_mode,
        decision=decision,
        anomaly_score=anomaly_score,
        predicted_class=predicted_class,
        class_scores=class_scores,
        sensor_trust_summary={"overall": overall_trust, "channels": {k: v["quality_status"] for k, v in channel_map.items()}},
        feature_contributions=explanations["contributions"],
        explanation_summary=summary,
    )
    db.add(pred)
    db.flush()

    diag = DiagnosticEvent(
        equipment_id=equipment.id,
        prediction_id=pred.id,
        policy_mode=policy_mode,
        outcome=outcome,
        distinction_category=distinction,
        overall_trust_status=overall_trust,
        missing_channels=missing_channels,
        sensor_fault_reasons=fault_reasons,
        summary=summary,
        evidence={
            "model_type": model_entry.model_type,
            "model_version": model_entry.version,
            "anomaly_score": anomaly_score,
            "class_scores": class_scores,
            "top_features": explanations["ranked_features"][:5],
        },
        latency_ms=latency_ms,
    )
    db.add(diag)

    if policy_mode == "TRUST_GATED_ML":
        equipment.trust_status = overall_trust
        if is_anomalous and overall_trust == "ACCEPTABLE":
            equipment.health_status = "CRITICAL" if (anomaly_score or 0) > 0.25 else "WARNING"
            if create_alerts:
                db.add(
                    Alert(
                        equipment_id=equipment.id,
                        severity="CRITICAL" if equipment.health_status == "CRITICAL" else "WARNING",
                        category="MACHINE_ANOMALY",
                        title=f"Machine Anomaly on {equipment.equipment_code} ({predicted_class})",
                        message=summary,
                        triggering_measurements={
                            "anomaly_score": anomaly_score,
                            "top_features": explanations["ranked_features"][:3],
                        },
                    )
                )
        elif not is_anomalous and overall_trust == "ACCEPTABLE":
            equipment.health_status = "HEALTHY"
    db.flush()

    return {
        "diagnostic": diag,
        "prediction": pred,
        "trust_assessment": trust_res,
        "feature_values": usable_features,
        "explanations": explanations,
    }
