"""Independent per-channel Sensor Trust Intelligence Engine.

Important Research Safeguard:
The returned `trust_score` (0-100) is a configurable heuristic data-quality indicator,
NOT a calibrated probability that the sensor reading is physically correct.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
import math
import numpy as np
from sqlalchemy.orm import Session

from app.models.entities import Equipment, RawMeasurement, SensorDefinition, SensorQualityEvent

TRUST_DISCLAIMER = (
    "Trust score (0-100) is a heuristic data-quality indicator evaluating signal integrity; "
    "it is NOT a calibrated probability and never proves mechanical failure on its own."
)


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None


def _linear_slope(values: np.ndarray) -> float:
    if len(values) < 4:
        return 0.0
    x = np.arange(len(values), dtype=float)
    x_mean = x.mean()
    y_mean = values.mean()
    denom = float(np.sum((x - x_mean) ** 2))
    if denom == 0:
        return 0.0
    return float(np.sum((x - x_mean) * (values - y_mean)) / denom)


def assess_channel(
    channel_name: str,
    sensor_def: Optional[SensorDefinition],
    series: list[Optional[float]],
    timestamps: list[datetime],
    all_channel_latest: dict[str, Optional[float]],
    data_source: str = "DEMO",
) -> dict[str, Any]:
    """Assess a single sensor channel independently across 9 data-quality checks."""
    display_name = sensor_def.display_name if sensor_def else channel_name.title()
    unit = sensor_def.unit if sensor_def else ""
    is_critical = sensor_def.is_critical if sensor_def else True
    min_exp = sensor_def.min_expected if sensor_def else 0.0
    max_exp = sensor_def.max_expected if sensor_def else 1000.0
    resolution = sensor_def.resolution if sensor_def else 0.01
    max_roc = sensor_def.max_rate_of_change if sensor_def else 25.0

    span = max(max_exp - min_exp, 1e-6)
    latest_val = series[-1] if series else None
    latest_ts = timestamps[-1] if timestamps else datetime.now(timezone.utc)

    valid_vals = [v for v in series if v is not None]
    missing_count = len(series) - len(valid_vals)
    missing_ratio = (missing_count / len(series)) if series else 1.0

    penalties: list[tuple[str, float, str]] = []
    methods_used: list[str] = []

    # 1. Missing Data
    if not series or latest_val is None or missing_ratio > 0.15:
        methods_used.append("MissingnessWindowCheck")
        if not series or len(valid_vals) == 0:
            penalties.append(("MISSING_DATA", 85.0, "No valid readings available in measurement window"))
        elif latest_val is None:
            penalties.append(("MISSING_DATA", 65.0, f"Latest reading missing/NaN ({missing_count}/{len(series)} missing)"))
        else:
            penalties.append(("MISSING_DATA", min(55.0, missing_ratio * 120.0), f"High dropout rate: {missing_ratio:.0%} missing samples"))

    arr = np.array(valid_vals, dtype=float) if valid_vals else np.array([], dtype=float)

    # 7. Range Violations
    if len(arr) > 0:
        methods_used.append("PhysicalBoundsCheck")
        out_of_range = [v for v in arr if v < min_exp or v > max_exp]
        if latest_val is not None and (latest_val < min_exp or latest_val > max_exp):
            penalties.append((
                "RANGE_VIOLATION",
                60.0,
                f"Latest reading {latest_val:.3f} {unit} outside valid range [{min_exp}, {max_exp}]",
            ))
        elif len(out_of_range) > 0:
            penalties.append((
                "RANGE_VIOLATION",
                30.0,
                f"{len(out_of_range)}/{len(arr)} samples out of bounds [{min_exp}, {max_exp}]",
            ))

    # 2. Stuck / Flatline Values (operating-condition & resolution-aware)
    if len(arr) >= 6:
        methods_used.append("ResolutionAwareFlatlineCheck")
        diffs = np.abs(np.diff(arr))
        val_range = float(np.max(arr) - np.min(arr))
        is_thermal = channel_name == "temperature"
        # Thermal channels can legitimately remain stable over short intervals; require longer exact-zero run
        min_flat_len = 12 if is_thermal else 6
        if len(arr) >= min_flat_len:
            tail = arr[-min_flat_len:]
            tail_range = float(np.max(tail) - np.min(tail))
            if tail_range <= resolution * 0.25 and (not is_thermal or float(np.std(tail)) == 0.0):
                # Also check if machine appears running (RPM > 50) while dynamic channel is frozen
                rpm_val = all_channel_latest.get("rpm")
                if not is_thermal or (rpm_val is not None and rpm_val > 100 and val_range == 0.0):
                    penalties.append((
                        "FLATLINE_STUCK",
                        62.0,
                        f"Signal stuck within {tail_range:.4f} {unit} over {min_flat_len} samples (<= sensor resolution {resolution})",
                    ))
        elif len(diffs) >= 5 and np.all(diffs[-5:] == 0.0) and not is_thermal:
            penalties.append(("FLATLINE_STUCK", 55.0, "Zero sample-to-sample variation on dynamic channel"))

    # 8. Implausible Rate of Change & 3. Sudden Spikes
    if len(arr) >= 4:
        methods_used.append("RobustMADSpikeAndROC")
        valid_pairs = [
            (timestamps[i], series[i])
            for i in range(len(series))
            if series[i] is not None and i < len(timestamps)
        ]
        max_observed_roc = 0.0
        for i in range(1, len(valid_pairs)):
            dt = max((_ensure_utc(valid_pairs[i][0]) - _ensure_utc(valid_pairs[i - 1][0])).total_seconds(), 1.0)
            roc = abs(valid_pairs[i][1] - valid_pairs[i - 1][1]) / dt
            if roc > max_observed_roc:
                max_observed_roc = roc
        if max_observed_roc > max_roc:
            penalties.append((
                "IMPLAUSIBLE_ROC",
                48.0,
                f"Rate of change {max_observed_roc:.2f} {unit}/s exceeds physical limit {max_roc} {unit}/s",
            ))

        median = float(np.median(arr))
        mad = float(np.median(np.abs(arr - median)))
        robust_scale = max(mad * 1.4826, resolution * 5.0, span * 0.01)
        latest_z = abs((arr[-1] - median) / robust_scale)
        max_z = float(np.max(np.abs(arr - median) / robust_scale))
        if latest_z > 6.0 or max_z > 7.5:
            penalties.append((
                "SUDDEN_SPIKE",
                42.0 if latest_z > 6.0 else 28.0,
                f"Isolated spike detected (robust z={max(latest_z, max_z):.1f})",
            ))

    # 4. Gradual Drift & 5. Fixed Bias
    if len(arr) >= 10:
        methods_used.append("LinearDriftAndBaselineBiasCheck")
        slope = _linear_slope(arr)
        norm_slope = abs(slope) * len(arr) / span
        # Significant monotonic drift without sudden step
        diffs = np.diff(arr)
        same_sign_ratio = max(np.mean(diffs > 0), np.mean(diffs < 0)) if len(diffs) > 0 else 0.0
        if norm_slope > 0.22 and same_sign_ratio >= 0.72:
            penalties.append((
                "GRADUAL_DRIFT",
                36.0,
                f"Persistent monotonic drift detected ({slope:+.3f} {unit}/sample over {len(arr)} samples)",
            ))

        # Fixed Bias check: steady low-variance offset far from expected mid-band (especially when machine is idle or compared to baseline)
        midpoint = (min_exp + max_exp) * 0.5
        std_val = float(np.std(arr))
        if channel_name == "vibration" and float(np.min(arr)) > max_exp * 0.45 and std_val < span * 0.03:
            penalties.append((
                "FIXED_BIAS",
                34.0,
                f"Sustained positive offset ({float(np.mean(arr)):.3f} {unit}) with low dynamic variance",
            ))
        elif abs(float(np.mean(arr)) - midpoint) > span * 0.46 and std_val < span * 0.015 and channel_name in ("current", "temperature"):
            penalties.append((
                "FIXED_BIAS",
                30.0,
                f"Reading clustered near boundary ({float(np.mean(arr)):.2f} {unit}), possible calibration bias",
            ))

    # 6. Excessive Noise
    if len(arr) >= 8:
        methods_used.append("HighFreqNoiseCheck")
        second_diff = np.diff(arr, n=2)
        noise_sigma = float(np.std(second_diff)) / math.sqrt(6.0) if len(second_diff) > 0 else 0.0
        if noise_sigma > span * 0.08:
            penalties.append((
                "EXCESSIVE_NOISE",
                38.0,
                f"High-frequency jitter sigma={noise_sigma:.3f} {unit} (>8% of channel span)",
            ))

    # 9. Cross-Channel Inconsistency
    methods_used.append("CrossChannelConsistencyCheck")
    rpm_now = all_channel_latest.get("rpm")
    cur_now = all_channel_latest.get("current")
    vib_now = all_channel_latest.get("vibration")
    if channel_name == "current" and rpm_now is not None and cur_now is not None:
        if rpm_now > 300 and cur_now < 0.05:
            penalties.append((
                "CROSS_CHANNEL_INCONSISTENCY",
                55.0,
                f"Motor RPM is {rpm_now:.0f} but current reads {cur_now:.3f} A (physically inconsistent)",
            ))
    if channel_name == "rpm" and cur_now is not None and rpm_now is not None:
        if cur_now > 1.2 and rpm_now <= 5.0:
            penalties.append((
                "CROSS_CHANNEL_INCONSISTENCY",
                45.0,
                f"Current draw is {cur_now:.2f} A while RPM reads {rpm_now:.1f} (stalled or Hall sensor fault)",
            ))
    if channel_name == "vibration" and rpm_now is not None and vib_now is not None:
        if rpm_now == 0.0 and vib_now > 0.4:
            penalties.append((
                "CROSS_CHANNEL_INCONSISTENCY",
                42.0,
                f"High vibration ({vib_now:.3f} g) reported while shaft RPM is 0",
            ))

    total_penalty = sum(p[1] for p in penalties)
    trust_score = max(0.0, min(100.0, round(100.0 - total_penalty, 1)))

    if trust_score >= 75.0:
        quality_status = "ACCEPTABLE"
    elif trust_score >= 45.0:
        quality_status = "DEGRADED"
    else:
        quality_status = "UNRELIABLE"

    detected_types = sorted({p[0] for p in penalties})
    fault_reason = "; ".join(p[2] for p in penalties) if penalties else None

    return {
        "sensor_name": channel_name,
        "display_name": display_name,
        "unit": unit,
        "is_critical": is_critical,
        "current_reading": latest_val,
        "quality_status": quality_status,
        "trust_score": trust_score,
        "trust_note": TRUST_DISCLAIMER,
        "fault_reason": fault_reason,
        "detected_fault_types": detected_types,
        "detection_method": ", ".join(dict.fromkeys(methods_used)) or "BaselineCheck",
        "window_size": len(series),
        "data_source": data_source,
        "timestamp": latest_ts,
    }


def assess_equipment_trust(
    db: Session,
    equipment: Equipment,
    window_size: int = 25,
    persist_events: bool = True,
    measurements_override: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Run independent channel-level sensor trust assessment for an equipment unit."""
    sensors = (
        db.query(SensorDefinition)
        .filter(SensorDefinition.equipment_id == equipment.id, SensorDefinition.is_active.is_(True))
        .all()
    )
    sensor_map = {s.channel_name: s for s in sensors}
    channels_to_check = list(sensor_map.keys()) if sensor_map else ["temperature", "vibration", "rpm", "current"]

    if measurements_override is not None:
        records = measurements_override[-window_size:]
        timestamps = [r.get("recorded_at", datetime.now(timezone.utc)) for r in records]
        data_source = records[-1].get("data_source", "FAULT_INJECTED") if records else equipment.data_source_mode
        series_map = {
            ch: [_safe_float(r.get(ch)) for r in records]
            for ch in channels_to_check
        }
    else:
        rows = (
            db.query(RawMeasurement)
            .filter(RawMeasurement.equipment_id == equipment.id)
            .order_by(RawMeasurement.recorded_at.desc(), RawMeasurement.id.desc())
            .limit(window_size)
            .all()
        )
        rows = list(reversed(rows))
        timestamps = [r.recorded_at for r in rows]
        data_source = rows[-1].data_source if rows else equipment.data_source_mode
        series_map = {
            ch: [_safe_float(getattr(r, ch, None) if hasattr(r, ch) else r.extra_channels.get(ch)) for r in rows]
            for ch in channels_to_check
        }

    latest_values = {
        ch: (vals[-1] if vals else None)
        for ch, vals in series_map.items()
    }

    channel_results = []
    for ch in channels_to_check:
        res = assess_channel(
            channel_name=ch,
            sensor_def=sensor_map.get(ch),
            series=series_map.get(ch, []),
            timestamps=timestamps,
            all_channel_latest=latest_values,
            data_source=data_source,
        )
        channel_results.append(res)

        if persist_events:
            db.add(
                SensorQualityEvent(
                    equipment_id=equipment.id,
                    sensor_name=res["sensor_name"],
                    current_reading=res["current_reading"],
                    quality_status=res["quality_status"],
                    trust_score=res["trust_score"],
                    fault_reason=res["fault_reason"],
                    detected_fault_types=res["detected_fault_types"],
                    detection_method=res["detection_method"],
                    window_size=res["window_size"],
                    data_source=res["data_source"],
                    assessed_at=res["timestamp"] if isinstance(res["timestamp"], datetime) else datetime.now(timezone.utc),
                )
            )

    critical_statuses = [c["quality_status"] for c in channel_results if c["is_critical"]]
    all_statuses = [c["quality_status"] for c in channel_results]
    if "UNRELIABLE" in critical_statuses or all_statuses.count("UNRELIABLE") >= 2:
        overall_status = "UNRELIABLE"
    elif "UNRELIABLE" in all_statuses or "DEGRADED" in all_statuses:
        overall_status = "DEGRADED"
    else:
        overall_status = "ACCEPTABLE"

    avg_score = round(
        sum(c["trust_score"] for c in channel_results) / max(len(channel_results), 1), 1
    )

    if persist_events:
        equipment.trust_status = overall_status
        db.flush()

    return {
        "equipment_id": equipment.id,
        "equipment_code": equipment.equipment_code,
        "overall_trust_status": overall_status,
        "overall_trust_score": avg_score,
        "trust_disclaimer": TRUST_DISCLAIMER,
        "channels": channel_results,
        "assessed_at": datetime.now(timezone.utc),
    }
