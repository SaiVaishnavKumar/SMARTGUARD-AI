"""Fault Injection Laboratory service for controlled sensor-fault simulation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
import numpy as np
from sqlalchemy.orm import Session

from app.models.entities import Equipment, FaultInjectionExperiment, RawMeasurement, SensorDefinition
from app.sensor_trust.engine import assess_equipment_trust

FAULT_DETECTION_MAP = {
    "DROPOUT": {"MISSING_DATA"},
    "FLATLINE": {"FLATLINE_STUCK"},
    "DRIFT": {"GRADUAL_DRIFT", "RANGE_VIOLATION"},
    "BIAS": {"FIXED_BIAS", "RANGE_VIOLATION"},
    "NOISE": {"EXCESSIVE_NOISE", "SUDDEN_SPIKE", "IMPLAUSIBLE_ROC"},
    "SPIKE": {"SUDDEN_SPIKE", "IMPLAUSIBLE_ROC", "RANGE_VIOLATION"},
}


def run_fault_injection(
    db: Session,
    equipment: Equipment,
    sensor_channel: str,
    fault_type: str,
    intensity: float,
    duration_seconds: int,
    record_count: int,
    persist_to_measurements: bool = True,
) -> FaultInjectionExperiment:
    """Inject a clearly labelled software fault into recent sensor data and evaluate trust detection."""
    sensor_def = (
        db.query(SensorDefinition)
        .filter(
            SensorDefinition.equipment_id == equipment.id,
            SensorDefinition.channel_name == sensor_channel,
        )
        .first()
    )
    min_exp = sensor_def.min_expected if sensor_def else 0.0
    max_exp = sensor_def.max_expected if sensor_def else 100.0
    span = max(max_exp - min_exp, 1.0)

    rows = (
        db.query(RawMeasurement)
        .filter(RawMeasurement.equipment_id == equipment.id, RawMeasurement.is_fault_injected.is_(False))
        .order_by(RawMeasurement.recorded_at.desc(), RawMeasurement.id.desc())
        .limit(record_count)
        .all()
    )
    rows = list(reversed(rows))

    now = datetime.now(timezone.utc)
    dt_step = max(duration_seconds / max(record_count, 1), 1.0)
    rng = np.random.default_rng(seed=42 + record_count + int(intensity * 10))

    baseline_records: list[dict[str, Any]] = []
    if len(rows) >= 8:
        for idx, r in enumerate(rows):
            baseline_records.append({
                "recorded_at": now - timedelta(seconds=(len(rows) - idx) * dt_step),
                "temperature": r.temperature if r.temperature is not None else 42.0,
                "vibration": r.vibration if r.vibration is not None else 0.18,
                "rpm": r.rpm if r.rpm is not None else 1450.0,
                "current": r.current if r.current is not None else 1.8,
                "data_source": r.data_source,
            })
    else:
        for idx in range(record_count):
            baseline_records.append({
                "recorded_at": now - timedelta(seconds=(record_count - idx) * dt_step),
                "temperature": float(42.0 + 0.3 * np.sin(idx * 0.3) + rng.normal(0, 0.08)),
                "vibration": float(0.18 + 0.02 * np.sin(idx * 0.5) + rng.normal(0, 0.006)),
                "rpm": float(1450.0 + 8.0 * np.sin(idx * 0.25) + rng.normal(0, 2.0)),
                "current": float(1.85 + 0.05 * np.cos(idx * 0.3) + rng.normal(0, 0.015)),
                "data_source": "SYNTHETIC_BASELINE",
            })

    trust_before_res = assess_equipment_trust(
        db, equipment, window_size=len(baseline_records), persist_events=False, measurements_override=baseline_records
    )
    channel_before = next(
        (c for c in trust_before_res["channels"] if c["sensor_name"] == sensor_channel),
        {"trust_score": 100.0},
    )
    trust_before = float(channel_before["trust_score"])

    original_signal = [rec.get(sensor_channel) for rec in baseline_records]
    injected_records = [dict(rec) for rec in baseline_records]
    injected_mask = [False] * len(injected_records)

    start_idx = max(0, len(injected_records) // 4)
    for i in range(start_idx, len(injected_records)):
        orig = injected_records[i].get(sensor_channel)
        if orig is None:
            orig = (min_exp + max_exp) * 0.5
        progress = (i - start_idx + 1) / max(len(injected_records) - start_idx, 1)

        if fault_type == "DROPOUT":
            injected_records[i][sensor_channel] = None
            injected_mask[i] = True
        elif fault_type == "FLATLINE":
            anchor = injected_records[start_idx].get(sensor_channel) or orig
            injected_records[i][sensor_channel] = float(anchor)
            injected_mask[i] = True
        elif fault_type == "DRIFT":
            injected_records[i][sensor_channel] = round(float(orig + progress * span * 0.35 * intensity), 4)
            injected_mask[i] = True
        elif fault_type == "BIAS":
            injected_records[i][sensor_channel] = round(float(orig + span * 0.48 * intensity), 4)
            injected_mask[i] = True
        elif fault_type == "NOISE":
            injected_records[i][sensor_channel] = round(float(orig + rng.normal(0, span * 0.14 * intensity)), 4)
            injected_mask[i] = True
        elif fault_type == "SPIKE":
            if i == len(injected_records) - 1 or i == (start_idx + len(injected_records)) // 2:
                injected_records[i][sensor_channel] = round(float(orig + span * 0.85 * intensity), 4)
                injected_mask[i] = True

        injected_records[i]["data_source"] = "FAULT_INJECTED"

    trust_after_res = assess_equipment_trust(
        db, equipment, window_size=len(injected_records), persist_events=True, measurements_override=injected_records
    )
    channel_after = next(
        (c for c in trust_after_res["channels"] if c["sensor_name"] == sensor_channel),
        {"trust_score": 0.0, "quality_status": "UNRELIABLE", "detected_fault_types": []},
    )
    trust_after = float(channel_after["trust_score"])
    detected_types = set(channel_after.get("detected_fault_types", []))
    expected_types = FAULT_DETECTION_MAP.get(fault_type, set())
    matched = bool(detected_types & expected_types) or channel_after["quality_status"] in ("DEGRADED", "UNRELIABLE")

    detection_result = (
        f"DETECTED ({channel_after['quality_status']}: {', '.join(sorted(detected_types)) or 'Quality Degraded'})"
        if matched
        else "UNDETECTED"
    )
    # Per-experiment detection accuracy across labelled windows (clean pre-fault vs injected tail)
    pre_fault_res = assess_equipment_trust(
        db,
        equipment,
        window_size=max(start_idx, 4),
        persist_events=False,
        measurements_override=injected_records[: max(start_idx, 4)],
    )
    pre_ch = next((c for c in pre_fault_res["channels"] if c["sensor_name"] == sensor_channel), None)
    clean_correct = 1.0 if (pre_ch and pre_ch["quality_status"] == "ACCEPTABLE") else 0.0
    fault_correct = 1.0 if matched else 0.0
    detection_accuracy = round(((clean_correct + fault_correct) / 2.0) * 100.0, 1)

    modified_signal = [rec.get(sensor_channel) for rec in injected_records]

    if persist_to_measurements:
        latest_db_row = (
            db.query(RawMeasurement)
            .filter(RawMeasurement.equipment_id == equipment.id)
            .order_by(RawMeasurement.recorded_at.desc(), RawMeasurement.id.desc())
            .first()
        )
        anchor_ts = now
        if latest_db_row:
            db_ts = latest_db_row.recorded_at if latest_db_row.recorded_at.tzinfo else latest_db_row.recorded_at.replace(tzinfo=timezone.utc)
            if db_ts >= anchor_ts:
                anchor_ts = db_ts
        tail_rows = injected_records[start_idx:]
        for offset, rec in enumerate(tail_rows, start=1):
            rec_ts = anchor_ts + timedelta(seconds=offset)
            db.add(
                RawMeasurement(
                    equipment_id=equipment.id,
                    data_source="FAULT_INJECTED",
                    scenario_name=f"INJECTED_{fault_type}",
                    recorded_at=rec_ts,
                    original_timestamp=rec_ts,
                    temperature=rec.get("temperature"),
                    vibration=rec.get("vibration"),
                    rpm=rec.get("rpm"),
                    current=rec.get("current"),
                    label=f"SENSOR_FAULT_{fault_type}",
                    is_fault_injected=True,
                    is_validated=True,
                )
            )
        equipment.last_updated_at = anchor_ts + timedelta(seconds=len(tail_rows))

    experiment = FaultInjectionExperiment(
        equipment_id=equipment.id,
        sensor_channel=sensor_channel,
        fault_type=fault_type,
        intensity=intensity,
        duration_seconds=duration_seconds,
        record_count=len(injected_records),
        status="COMPLETED",
        label_note="SOFTWARE_INJECTED_FAULT (Not a physical motor failure)",
        trust_before=trust_before,
        trust_after=trust_after,
        detection_result=detection_result,
        detection_accuracy=detection_accuracy,
        original_signal=original_signal,
        modified_signal=modified_signal,
        details={
            "expected_fault_tags": sorted(expected_types),
            "detected_fault_tags": sorted(detected_types),
            "fault_reason": channel_after.get("fault_reason"),
            "quality_status_after": channel_after.get("quality_status"),
            "injected_indices": [i for i, flag in enumerate(injected_mask) if flag],
        },
    )
    db.add(experiment)
    db.flush()
    return experiment
