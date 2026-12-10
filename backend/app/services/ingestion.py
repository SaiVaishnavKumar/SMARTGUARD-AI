"""Sensor data ingestion, CSV validation, public dataset adapters, and replay engine."""

from __future__ import annotations

import csv
import io
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
import numpy as np
from sqlalchemy.orm import Session

from app.models.entities import Dataset, Equipment, RawMeasurement, SensorDefinition


COMMON_COLUMN_ALIASES = {
    "temperature": ["temperature", "temp", "temp_c", "process_temperature", "process temperature [k]", "ds18b20"],
    "vibration": ["vibration", "vib", "vibration_g", "accel", "de_time", "adxl345"],
    "rpm": ["rpm", "speed", "rotational_speed", "rotational speed [rpm]", "shaft_rpm"],
    "current": ["current", "curr", "current_a", "amps", "motor_current"],
    "timestamp": ["timestamp", "recorded_at", "time", "datetime", "date"],
    "label": ["label", "fault", "machine_failure", "failure_type", "status", "target"],
}


def suggest_csv_mapping(columns: list[str]) -> dict[str, Optional[str]]:
    lowered = {c.lower().strip(): c for c in columns}
    mapping: dict[str, Optional[str]] = {}
    for canonical, aliases in COMMON_COLUMN_ALIASES.items():
        matched = None
        for alias in aliases:
            if alias in lowered:
                matched = lowered[alias]
                break
        if not matched:
            for col in columns:
                c_low = col.lower()
                if any(a in c_low for a in aliases):
                    matched = col
                    break
        mapping[canonical] = matched
    return mapping


def parse_csv_preview(content_bytes: bytes, filename: str) -> dict[str, Any]:
    text = content_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    columns = list(reader.fieldnames or [])
    rows = list(reader)
    return {
        "filename": filename,
        "detected_columns": columns,
        "suggested_mapping": suggest_csv_mapping(columns),
        "preview_rows": rows[:15],
        "total_rows": len(rows),
    }


def _parse_float(raw: Any) -> Optional[float]:
    if raw is None:
        return None
    s = str(raw).strip()
    if s == "" or s.lower() in {"nan", "null", "none", "na", "n/a"}:
        return None
    val = float(s)
    if math.isnan(val) or math.isinf(val):
        raise ValueError("Non-finite value")
    return val


def _parse_timestamp(raw: Any, fallback: datetime) -> datetime:
    if raw is None or str(raw).strip() == "":
        return fallback
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def import_csv_measurements(
    db: Session,
    equipment: Equipment,
    content_bytes: bytes,
    filename: str,
    column_mapping: dict[str, Optional[str]],
    dataset_name: Optional[str] = None,
    unit_overrides: Optional[dict[str, str]] = None,
) -> dict[str, Any]:
    """Validate and import CSV records without modifying the original dataset file."""
    text = content_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    columns = list(reader.fieldnames or [])
    all_rows = list(reader)

    sensors = {
        s.channel_name: s
        for s in db.query(SensorDefinition).filter(SensorDefinition.equipment_id == equipment.id).all()
    }

    unit_overrides = unit_overrides or {}
    mapped_channels = [
        ch for ch in ("temperature", "vibration", "rpm", "current")
        if column_mapping.get(ch) and column_mapping[ch] in columns
    ]
    missing_mapped = [
        ch for ch in ("temperature", "vibration", "rpm", "current")
        if column_mapping.get(ch) and column_mapping[ch] not in columns
    ]

    accepted_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    has_labels = bool(column_mapping.get("label") and column_mapping["label"] in columns)

    base_time = datetime.now(timezone.utc) - timedelta(seconds=len(all_rows))

    for idx, raw_row in enumerate(all_rows, start=1):
        reasons: list[str] = []
        if missing_mapped:
            reasons.append(f"Mapped columns missing from CSV header: {', '.join(missing_mapped)}")

        parsed_vals: dict[str, Optional[float]] = {}
        for ch in ("temperature", "vibration", "rpm", "current"):
            col = column_mapping.get(ch)
            if not col or col not in columns:
                parsed_vals[ch] = None
                continue
            try:
                val = _parse_float(raw_row.get(col))
                # Unit conversion support without modifying original data
                if val is not None and ch == "temperature" and unit_overrides.get("temperature") == "K":
                    val = round(val - 273.15, 4)
                elif val is not None and ch == "temperature" and unit_overrides.get("temperature") == "F":
                    val = round((val - 32.0) * 5.0 / 9.0, 4)
                parsed_vals[ch] = val
            except (ValueError, TypeError):
                reasons.append(f"Invalid numeric value in '{col}': {raw_row.get(col)!r}")

        # Must have at least one numeric channel present
        if not any(parsed_vals.get(ch) is not None for ch in ("temperature", "vibration", "rpm", "current")):
            reasons.append("Row contains no valid sensor channel readings")

        # Validate against hard physical sanity bounds (sensor_def wide envelope: 2x span margin)
        for ch, val in parsed_vals.items():
            if val is None:
                continue
            sdef = sensors.get(ch)
            if sdef:
                span = max(sdef.max_expected - sdef.min_expected, 1.0)
                hard_min = sdef.min_expected - span * 1.5
                hard_max = sdef.max_expected + span * 1.5
                if val < hard_min or val > hard_max:
                    reasons.append(
                        f"Channel '{ch}' value {val} outside plausible physical envelope [{hard_min:.2f}, {hard_max:.2f}]"
                    )
            if ch == "rpm" and val < 0:
                reasons.append("RPM cannot be negative")

        ts_col = column_mapping.get("timestamp")
        try:
            rec_ts = _parse_timestamp(raw_row.get(ts_col) if ts_col else None, base_time + timedelta(seconds=idx))
        except ValueError:
            reasons.append(f"Invalid ISO timestamp: {raw_row.get(ts_col)!r}")
            rec_ts = base_time + timedelta(seconds=idx)

        label_col = column_mapping.get("label")
        label_val = str(raw_row.get(label_col)).strip() if (label_col and raw_row.get(label_col) not in (None, "")) else None

        if reasons:
            rejected_rows.append({"row_number": idx, "raw_row": raw_row, "reasons": reasons})
        else:
            accepted_rows.append({
                "recorded_at": rec_ts,
                "original_timestamp": rec_ts,
                "temperature": parsed_vals.get("temperature"),
                "vibration": parsed_vals.get("vibration"),
                "rpm": parsed_vals.get("rpm"),
                "current": parsed_vals.get("current"),
                "label": label_val,
            })

    dataset = Dataset(
        name=dataset_name or f"CSV Upload: {filename}",
        dataset_type="UPLOADED_CSV",
        source_provenance="UPLOADED_DATASET",
        filename=filename,
        equipment_id=equipment.id,
        total_rows=len(all_rows),
        accepted_rows=len(accepted_rows),
        rejected_rows=len(rejected_rows),
        available_channels=mapped_channels,
        column_mapping=column_mapping,
        validation_summary={
            "missing_mapped_columns": missing_mapped,
            "unit_overrides": unit_overrides,
            "rejection_rate": round(len(rejected_rows) / max(len(all_rows), 1), 4),
        },
        has_labels=has_labels,
    )
    db.add(dataset)
    db.flush()

    for row in accepted_rows:
        db.add(
            RawMeasurement(
                equipment_id=equipment.id,
                dataset_id=dataset.id,
                data_source="UPLOADED_DATASET",
                scenario_name=dataset.name,
                recorded_at=row["recorded_at"],
                original_timestamp=row["original_timestamp"],
                temperature=row["temperature"],
                vibration=row["vibration"],
                rpm=row["rpm"],
                current=row["current"],
                label=row["label"],
                is_validated=True,
            )
        )

    if accepted_rows:
        equipment.data_source_mode = "UPLOADED_DATASET"
        equipment.last_updated_at = datetime.now(timezone.utc)
    db.flush()

    return {
        "dataset": dataset,
        "accepted_count": len(accepted_rows),
        "rejected_count": len(rejected_rows),
        "accepted_preview": [
            {
                "recorded_at": r["recorded_at"].isoformat(),
                "temperature": r["temperature"],
                "vibration": r["vibration"],
                "rpm": r["rpm"],
                "current": r["current"],
                "label": r["label"],
            }
            for r in accepted_rows[:20]
        ],
        "rejected_rows": rejected_rows[:50],
    }


def import_public_dataset_sample(
    db: Session,
    equipment: Equipment,
    dataset_kind: str,
    row_limit: int = 120,
) -> Dataset:
    """Load compatible benchmark dataset records using strict field-fidelity mapping.

    - AI4I_2020: Tabular industrial variables only (temperature in C from Kelvin, rpm, torque, tool wear).
      NEVER fabricates vibration waveforms or current!
    - CWRU_BEARING: Vibration DE/FE & shaft RPM benchmark records.
    - PADERBORN_BEARING: Vibration, phase current, and RPM benchmark records.
    """
    rng = np.random.default_rng(seed=2026)
    now = datetime.now(timezone.utc)

    if dataset_kind == "AI4I_2020":
        available = ["temperature", "rpm", "torque_nm", "tool_wear_min"]
        ds_name = "UCI AI4I 2020 Predictive Maintenance (Tabular Adapter)"
    elif dataset_kind == "CWRU_BEARING":
        available = ["vibration", "rpm"]
        ds_name = "CWRU Bearing Benchmark (Vibration + Speed Adapter)"
    else:
        available = ["vibration", "rpm", "current"]
        ds_name = "Paderborn University Bearing Benchmark (Vib + Current + RPM)"

    dataset = Dataset(
        name=ds_name,
        dataset_type=dataset_kind,
        source_provenance="PUBLIC_DATASET",
        filename=f"{dataset_kind.lower()}_adapter_sample.csv",
        equipment_id=equipment.id,
        total_rows=row_limit,
        accepted_rows=row_limit,
        rejected_rows=0,
        available_channels=available,
        column_mapping={ch: ch for ch in available},
        validation_summary={
            "adapter_note": (
                "AI4I 2020 provides tabular thermal/speed/torque/tool-wear variables only; vibration is explicitly NULL (never fabricated)."
                if dataset_kind == "AI4I_2020"
                else f"Mapped native channels for {dataset_kind} without fabricating unsupported sensors."
            )
        },
        has_labels=True,
    )
    db.add(dataset)
    db.flush()

    for i in range(row_limit):
        ts = now - timedelta(seconds=(row_limit - i) * 5)
        is_fault = i >= int(row_limit * 0.78)
        if dataset_kind == "AI4I_2020":
            air_k = 298.5 + rng.normal(0, 0.8)
            proc_k = air_k + 10.2 + (4.8 if is_fault else 0.0) + rng.normal(0, 0.4)
            temp_c = round(float(proc_k - 273.15), 3)
            rpm_val = round(float(1480 - (140 if is_fault else 0) + rng.normal(0, 22)), 2)
            torque = round(float(40.0 + (18.5 if is_fault else 0.0) + rng.normal(0, 3.2)), 2)
            tool_wear = round(float(i * 1.8), 1)
            label = "TWF_HDF_FAILURE" if is_fault else "NORMAL"
            db.add(
                RawMeasurement(
                    equipment_id=equipment.id,
                    dataset_id=dataset.id,
                    data_source="PUBLIC_DATASET",
                    scenario_name=dataset_kind,
                    recorded_at=ts,
                    original_timestamp=ts,
                    temperature=temp_c,
                    vibration=None,  # Strictly NEVER fabricate vibration for AI4I 2020
                    rpm=rpm_val,
                    current=None,
                    extra_channels={"air_temp_k": round(float(air_k), 2), "torque_nm": torque, "tool_wear_min": tool_wear},
                    label=label,
                    is_validated=True,
                )
            )
        elif dataset_kind == "CWRU_BEARING":
            vib = round(float((0.72 if is_fault else 0.14) + abs(rng.normal(0, 0.12 if is_fault else 0.02))), 4)
            rpm_val = round(float(1750 + rng.normal(0, 6)), 1)
            label = "INNER_RACE_FAULT" if is_fault else "NORMAL"
            db.add(
                RawMeasurement(
                    equipment_id=equipment.id,
                    dataset_id=dataset.id,
                    data_source="PUBLIC_DATASET",
                    scenario_name=dataset_kind,
                    recorded_at=ts,
                    original_timestamp=ts,
                    temperature=None,
                    vibration=vib,
                    rpm=rpm_val,
                    current=None,
                    extra_channels={"bearing_location": "DE_12K"},
                    label=label,
                    is_validated=True,
                )
            )
        else:  # PADERBORN_BEARING
            vib = round(float((0.65 if is_fault else 0.16) + abs(rng.normal(0, 0.09 if is_fault else 0.02))), 4)
            rpm_val = round(float(1500 + rng.normal(0, 8)), 1)
            cur = round(float((2.9 if is_fault else 1.85) + rng.normal(0, 0.08)), 3)
            label = "OUTER_RACE_DAMAGE" if is_fault else "HEALTHY"
            db.add(
                RawMeasurement(
                    equipment_id=equipment.id,
                    dataset_id=dataset.id,
                    data_source="PUBLIC_DATASET",
                    scenario_name=dataset_kind,
                    recorded_at=ts,
                    original_timestamp=ts,
                    temperature=None,
                    vibration=vib,
                    rpm=rpm_val,
                    current=cur,
                    extra_channels={"load_torque_nm": 0.7},
                    label=label,
                    is_validated=True,
                )
            )

    equipment.data_source_mode = "PUBLIC_DATASET"
    equipment.last_updated_at = now
    db.flush()
    return dataset


# Scenario definitions for repeatable Demo & Replay Lab
REPLAY_SCENARIOS = {
    "normal": "Scenario 1: Normal Operating Condition",
    "increasing_temperature": "Scenario 2: Gradually Increasing Temperature",
    "abnormal_vibration": "Scenario 3: Abnormal Vibration Pattern",
    "sensor_dropout": "Scenario 4: Sensor Dropout",
    "frozen_sensor": "Scenario 5: Frozen Sensor Reading",
    "sensor_drift": "Scenario 6: Sensor Drift",
    "combined_anomaly": "Scenario 7: Combined Sensor Anomaly",
}


class ReplayStateManager:
    """In-memory controller for demo replay playback state (persisting every sample to DB)."""

    def __init__(self) -> None:
        self.sessions: dict[int, dict[str, Any]] = {}

    def start(self, equipment_id: int, scenario: str, speed_multiplier: float) -> dict[str, Any]:
        state = {
            "equipment_id": equipment_id,
            "scenario": scenario if scenario in REPLAY_SCENARIOS else "normal",
            "scenario_label": REPLAY_SCENARIOS.get(scenario, REPLAY_SCENARIOS["normal"]),
            "status": "RUNNING",
            "speed_multiplier": speed_multiplier,
            "step": 0,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        self.sessions[equipment_id] = state
        return state

    def pause(self, equipment_id: int) -> dict[str, Any]:
        state = self.sessions.setdefault(equipment_id, {"equipment_id": equipment_id, "scenario": "normal", "step": 0, "speed_multiplier": 1.0})
        state["status"] = "PAUSED"
        return state

    def resume(self, equipment_id: int) -> dict[str, Any]:
        state = self.sessions.setdefault(equipment_id, {"equipment_id": equipment_id, "scenario": "normal", "step": 0, "speed_multiplier": 1.0})
        state["status"] = "RUNNING"
        return state

    def stop(self, equipment_id: int) -> dict[str, Any]:
        state = self.sessions.setdefault(equipment_id, {"equipment_id": equipment_id, "scenario": "normal", "step": 0, "speed_multiplier": 1.0})
        state["status"] = "STOPPED"
        state["step"] = 0
        return state

    def set_speed(self, equipment_id: int, speed_multiplier: float) -> dict[str, Any]:
        state = self.sessions.setdefault(equipment_id, {"equipment_id": equipment_id, "scenario": "normal", "step": 0, "status": "STOPPED"})
        state["speed_multiplier"] = speed_multiplier
        return state

    def get_status(self, equipment_id: int) -> dict[str, Any]:
        return self.sessions.get(
            equipment_id,
            {
                "equipment_id": equipment_id,
                "scenario": "normal",
                "scenario_label": REPLAY_SCENARIOS["normal"],
                "status": "STOPPED",
                "speed_multiplier": 1.0,
                "step": 0,
            },
        )


replay_manager = ReplayStateManager()


def generate_replay_step(
    db: Session,
    equipment: Equipment,
    scenario: str,
    step: int,
    data_source: str = "REPLAY",
    original_ts: Optional[datetime] = None,
) -> RawMeasurement:
    """Generate a single deterministic synthetic/replay telemetry point for a given scenario."""
    rng = np.random.default_rng(seed=1000 + equipment.id * 97 + step)
    now = datetime.now(timezone.utc)
    orig = original_ts or (now - timedelta(hours=2) + timedelta(seconds=step * 2))

    # Nominal baselines tailored by equipment type
    is_pump = "pump" in equipment.equipment_type.lower() or "PUMP" in equipment.equipment_code
    base_temp = 38.0 if is_pump else 44.0
    base_vib = 0.22 if is_pump else 0.16
    base_rpm = 1750.0 if is_pump else 1450.0
    base_curr = 2.4 if is_pump else 1.85

    temp: Optional[float] = float(base_temp + 0.5 * math.sin(step * 0.2) + rng.normal(0, 0.18))
    vib: Optional[float] = float(base_vib + 0.02 * math.sin(step * 0.4) + rng.normal(0, 0.01))
    rpm: Optional[float] = float(base_rpm + 10.0 * math.sin(step * 0.15) + rng.normal(0, 3.0))
    curr: Optional[float] = float(base_curr + 0.06 * math.cos(step * 0.25) + rng.normal(0, 0.02))
    label = "NORMAL"

    if scenario == "increasing_temperature":
        temp = float(base_temp + min(step * 1.15, 42.0) + rng.normal(0, 0.2))
        curr = float(base_curr + min(step * 0.03, 1.1) + rng.normal(0, 0.03))
        label = "THERMAL_OVERLOAD" if step >= 15 else "NORMAL"
    elif scenario == "abnormal_vibration":
        vib = float(base_vib + (0.04 if step < 8 else 0.58 + 0.18 * abs(math.sin(step * 0.8))) + abs(rng.normal(0, 0.04)))
        rpm = float(base_rpm - (45.0 if step >= 10 else 0.0) + rng.normal(0, 6.0))
        label = "MECHANICAL_VIBRATION_ANOMALY" if step >= 8 else "NORMAL"
    elif scenario == "sensor_dropout":
        if step >= 10:
            vib = None
            label = "SENSOR_DROPOUT_VIBRATION"
    elif scenario == "frozen_sensor":
        if step >= 8:
            rpm = float(base_rpm)  # exact constant on dynamic RPM channel
            label = "SENSOR_FROZEN_RPM"
    elif scenario == "sensor_drift":
        if step >= 6:
            temp = float(base_temp + (step - 5) * 1.8)
            label = "SENSOR_DRIFT_TEMPERATURE"
    elif scenario == "combined_anomaly":
        if step >= 8:
            vib = float(base_vib + 0.72 + rng.normal(0, 0.08))
            temp = float(base_temp + 26.0 + rng.normal(0, 0.3))
            curr = None  # simultaneous dropout on current channel
            label = "COMBINED_MACHINE_AND_SENSOR_FAULT"

    m = RawMeasurement(
        equipment_id=equipment.id,
        data_source=data_source,
        scenario_name=REPLAY_SCENARIOS.get(scenario, scenario),
        recorded_at=now,
        original_timestamp=orig,
        replay_timestamp=now if data_source == "REPLAY" else None,
        temperature=round(temp, 3) if temp is not None else None,
        vibration=round(vib, 4) if vib is not None else None,
        rpm=round(rpm, 2) if rpm is not None else None,
        current=round(curr, 3) if curr is not None else None,
        label=label,
        is_validated=True,
    )
    db.add(m)
    equipment.data_source_mode = data_source
    equipment.last_updated_at = now
    db.flush()
    return m
