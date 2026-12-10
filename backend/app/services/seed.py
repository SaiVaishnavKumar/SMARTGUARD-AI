"""Deterministic idempotent demonstration environment seeder."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import get_password_hash
from app.ml.engine import train_model_pipeline
from app.models.entities import (
    Alert,
    Device,
    Equipment,
    KnowledgeDocument,
    MaintenanceLog,
    ModelRegistryEntry,
    RawMeasurement,
    SensorDefinition,
    User,
)
from app.rag.engine import ingest_knowledge_document
from app.sensor_trust.engine import assess_equipment_trust


DEFAULT_SOPS = [
    (
        "Industrial DC Motor Preventive Maintenance & Troubleshooting SOP",
        "dc_motor_sop.md",
        """# Industrial DC Motor Preventive Maintenance SOP

## Thermal & Winding Temperature Inspection
When motor casing temperature exceeds warning thresholds (>68 C) under normal shaft load:
- Verify cooling fan airflow and clear dust from ventilation fins.
- Inspect armature and field winding resistance with a calibrated multimeter after lock-out/tag-out.
- Check ambient enclosure ventilation and verify DS18B20 thermal probe mounting contact.

## Bearing & Vibration Diagnostics
Elevated radial vibration (>0.45 g RMS) accompanied by speed fluctuation may indicate shaft misalignment, rotor unbalance, or bearing race wear:
- Inspect shaft coupling alignment and mounting bolts before assuming bearing replacement.
- Listen for periodic impact noise using a mechanical stethoscope during controlled low-speed inspection.
- Verify ADXL345 accelerometer rigid mounting on the bearing housing; loose adhesive mounts cause false broadband noise.

## Current & Hall-Effect RPM Sensor Checks
If current reading drops near zero while shaft RPM remains high, suspect an open current-sense loop or ACS712/INA219 wiring fault rather than motor failure.
If RPM suddenly reads flatline constant while motor current fluctuates normally, inspect the A3144 Hall-effect sensor gap and magnet disk alignment.""",
    ),
    (
        "Sensor Reliability & Trust-Gated Diagnostics Field Guide",
        "sensor_trust_guide.md",
        """# Sensor Reliability & Trust-Gated Diagnostics Guide

## Distinguishing Sensor Faults from Machine Failures
SMARTGUARD AI separates signal data-quality evaluation from mechanical health classification:
- Missing Data / Dropout: Check telemetry cabling, loose jumper pins, or Wi-Fi/MQTT packet loss before inspecting the motor.
- Stuck / Flatline Signal: Inspect ADC freeze, I2C bus lockup on ADXL345, or disconnected Hall sensor pull-up resistor.
- Gradual Drift & Fixed Bias: Perform zero-offset calibration and compare against a secondary reference thermometer or handheld tachometer.
- Cross-Channel Inconsistency: Verify physical consistency between shaft speed (RPM), armature current (A), and vibration (g).

## Human-in-the-Loop Maintenance Approval
All AI Copilot suggestions are advisory only. A certified maintenance technician must review diagnostic evidence and sensor trust logs prior to lock-out/tag-out or physical teardown.""",
    ),
    (
        "Centrifugal Water Pump & Cooling Fan Inspection Manual",
        "pump_cooling_manual.md",
        """# Centrifugal Water Pump & Cooling Motor Manual

## Cavitation & Impeller Vibration
Abnormal pump vibration paired with erratic motor current draw can indicate air entrainment, suction blockage, or impeller wear:
- Inspect suction strainer and verify inlet valve is fully open.
- Check mechanical seal housing for weeping or overheating.
- Confirm pump operates within nominal RPM band (1400-1900 RPM) without cavitation rattle.""",
    ),
]


def seed_demo_environment(db: Session) -> None:
    """Seed initial user, 3 equipment units, Phase II devices, demo measurements, SOPs, and baseline ML models."""
    settings = get_settings()

    # 1. Seed default engineer account
    if not db.query(User).filter(User.email == "engineer@smartguard.ai").first():
        db.add(
            User(
                email="engineer@smartguard.ai",
                full_name="Lead Reliability Engineer",
                hashed_password=get_password_hash("SmartGuard@2026"),
                role="admin",
                is_active=True,
            )
        )
        db.flush()

    # 2. Seed initial 3 equipment units
    equipment_specs = [
        {
            "equipment_code": "SG-MOTOR-001",
            "name": "Industrial DC Motor",
            "equipment_type": "Rotating Machinery",
            "location": "Test Bay 1 - Primary Drive",
            "description": "Primary 24V/48V industrial DC motor bench asset for Phase I demo and Phase II ESP32 monitoring.",
            "sensors": [
                ("temperature", "Motor Winding Temperature", "C", 15.0, 85.0, 68.0, 80.0, 1.0, 0.05, 8.0, True),
                ("vibration", "Bearing Housing Vibration", "g", 0.01, 1.20, 0.48, 0.85, 50.0, 0.002, 1.5, True),
                ("rpm", "Shaft Speed", "rpm", 200.0, 2200.0, 1950.0, 2150.0, 10.0, 1.0, 450.0, True),
                ("current", "Armature Current", "A", 0.1, 6.0, 4.2, 5.4, 10.0, 0.01, 3.0, True),
            ],
        },
        {
            "equipment_code": "SG-MOTOR-002",
            "name": "Industrial Cooling Motor",
            "equipment_type": "Cooling Blower Drive",
            "location": "Test Bay 2 - Thermal Loop",
            "description": "Auxiliary blower motor operating under thermal load step profiles.",
            "sensors": [
                ("temperature", "Stator Temperature", "C", 18.0, 90.0, 72.0, 84.0, 1.0, 0.05, 8.0, True),
                ("vibration", "Fan Housing Vibration", "g", 0.01, 1.00, 0.42, 0.78, 50.0, 0.002, 1.2, True),
                ("rpm", "Blower Speed", "rpm", 300.0, 2000.0, 1800.0, 1950.0, 10.0, 1.0, 400.0, True),
                ("current", "Motor Current", "A", 0.1, 5.0, 3.5, 4.5, 10.0, 0.01, 2.5, False),
            ],
        },
        {
            "equipment_code": "SG-PUMP-001",
            "name": "Industrial Water Pump",
            "equipment_type": "Centrifugal Pump",
            "location": "Hydraulic Skid B",
            "description": "Centrifugal recirculation pump monitored for cavitation, thermal rise, and sensor faults.",
            "sensors": [
                ("temperature", "Seal Housing Temperature", "C", 15.0, 80.0, 62.0, 74.0, 1.0, 0.05, 6.0, True),
                ("vibration", "Impeller Vibration", "g", 0.02, 1.40, 0.55, 0.95, 50.0, 0.002, 1.8, True),
                ("rpm", "Pump Shaft Speed", "rpm", 400.0, 2400.0, 2100.0, 2300.0, 10.0, 1.0, 500.0, True),
                ("current", "Pump Load Current", "A", 0.2, 8.0, 5.8, 7.2, 10.0, 0.01, 3.5, True),
            ],
        },
    ]

    seeded_eq: list[Equipment] = []
    for spec in equipment_specs:
        eq = db.query(Equipment).filter(Equipment.equipment_code == spec["equipment_code"]).first()
        if not eq:
            eq = Equipment(
                equipment_code=spec["equipment_code"],
                name=spec["name"],
                equipment_type=spec["equipment_type"],
                location=spec["location"],
                description=spec["description"],
                operating_status="RUNNING",
                health_status="HEALTHY",
                trust_status="ACCEPTABLE",
                sampling_frequency_hz=1.0,
                data_source_mode="DEMO",
                last_updated_at=datetime.now(timezone.utc),
            )
            db.add(eq)
            db.flush()
            for ch, disp, unit, mn, mx, warn, crit, freq, res, roc, is_crit in spec["sensors"]:
                db.add(
                    SensorDefinition(
                        equipment_id=eq.id,
                        channel_name=ch,
                        display_name=disp,
                        unit=unit,
                        min_expected=mn,
                        max_expected=mx,
                        warning_threshold=warn,
                        critical_threshold=crit,
                        sampling_frequency_hz=freq,
                        resolution=res,
                        max_rate_of_change=roc,
                        is_critical=is_crit,
                        is_active=True,
                    )
                )
            db.flush()
        seeded_eq.append(eq)

    # 3. Seed Phase II hardware-ready ESP32 Device entries (clearly OFFLINE in Phase I)
    if db.query(Device).count() == 0:
        db.add(
            Device(
                device_id="SG-ESP32-001",
                equipment_id=seeded_eq[0].id,
                hardware_type="ESP32_DEVKIT_V1",
                firmware_version="1.0.0",
                auth_token_hash=get_password_hash("esp32-dev-token-001"),
                status="OFFLINE",
                phase_label="PHASE_II_HARDWARE_READY",
                sensor_mapping={"temperature": "DS18B20", "vibration": "ADXL345", "rpm": "A3144", "current": "INA219"},
            )
        )
        db.add(
            Device(
                device_id="SG-ESP32-002",
                equipment_id=seeded_eq[2].id,
                hardware_type="ESP32_S3_NODE",
                firmware_version="1.0.0",
                auth_token_hash=get_password_hash("esp32-dev-token-002"),
                status="OFFLINE",
                phase_label="PHASE_II_HARDWARE_READY",
                sensor_mapping={"temperature": "DS18B20", "vibration": "ADXL345", "rpm": "A3144", "current": "ACS712"},
            )
        )
        db.flush()

    # 4. Seed repeatable labelled synthetic demo telemetry if empty
    if db.query(RawMeasurement).count() == 0:
        now = datetime.now(timezone.utc)
        rng = np.random.default_rng(seed=202601)
        for eq_idx, eq in enumerate(seeded_eq):
            n_points = 72
            for i in range(n_points):
                ts = now - timedelta(minutes=(n_points - i))
                # First 54 points normal; last 18 points for SG-MOTOR-002 elevated thermal/vibration for realistic demo diversity
                elevated = (eq.equipment_code == "SG-MOTOR-002") and (i >= 54)
                base_temp = 39.0 + eq_idx * 2.5
                base_vib = 0.16 + eq_idx * 0.03
                base_rpm = 1450.0 + eq_idx * 120.0
                base_cur = 1.85 + eq_idx * 0.35

                temp = base_temp + (24.0 if elevated else 0.0) + 0.6 * math.sin(i * 0.25) + float(rng.normal(0, 0.2))
                vib = base_vib + (0.45 if elevated else 0.0) + 0.02 * math.sin(i * 0.5) + abs(float(rng.normal(0, 0.015)))
                rpm = base_rpm - (95.0 if elevated else 0.0) + 10.0 * math.sin(i * 0.2) + float(rng.normal(0, 3.0))
                cur = base_cur + (1.4 if elevated else 0.0) + 0.05 * math.cos(i * 0.3) + float(rng.normal(0, 0.02))

                db.add(
                    RawMeasurement(
                        equipment_id=eq.id,
                        data_source="DEMO",
                        scenario_name="Scenario 2: Gradually Increasing Temperature" if elevated else "Scenario 1: Normal Operating Condition",
                        recorded_at=ts,
                        original_timestamp=ts,
                        temperature=round(temp, 3),
                        vibration=round(vib, 4),
                        rpm=round(rpm, 2),
                        current=round(cur, 3),
                        label="THERMAL_VIBRATION_ANOMALY" if elevated else "NORMAL",
                        is_validated=True,
                    )
                )
            eq.last_updated_at = now
            if eq.equipment_code == "SG-MOTOR-002":
                eq.health_status = "WARNING"
        db.flush()

        for eq in seeded_eq:
            assess_equipment_trust(db, eq, window_size=20, persist_events=True)

    # 5. Seed approved maintenance documents in RAG knowledge base
    if db.query(KnowledgeDocument).count() == 0:
        for title, fname, body in DEFAULT_SOPS:
            file_path = settings.documents_dir / fname
            file_path.write_text(body, encoding="utf-8")
            ingest_knowledge_document(db, title=title, filename=fname, content_bytes=body.encode("utf-8"))

    # 6. Seed initial Isolation Forest & Random Forest models if registry is empty
    if db.query(ModelRegistryEntry).count() == 0:
        train_model_pipeline(db, model_type="ISOLATION_FOREST", equipment_id=seeded_eq[0].id)
        try:
            train_model_pipeline(db, model_type="RANDOM_FOREST")
        except ValueError:
            pass

    # 7. Seed initial alert & maintenance log if empty
    if db.query(Alert).count() == 0:
        motor2 = seeded_eq[1]
        alert = Alert(
            equipment_id=motor2.id,
            sensor_name="temperature, vibration",
            severity="WARNING",
            category="MACHINE_ANOMALY",
            title=f"Elevated Thermal & Vibration Trend on {motor2.equipment_code}",
            message="Synthetic demo scenario detected elevated temperature (+24 C above baseline) and vibration (0.61 g) while sensor trust remains ACCEPTABLE.",
            triggering_measurements={"temperature": 66.2, "vibration": 0.61, "data_source": "DEMO"},
            status="OPEN",
        )
        db.add(alert)
        db.flush()
        db.add(
            MaintenanceLog(
                equipment_id=seeded_eq[0].id,
                action_type="SENSOR_CALIBRATION",
                performed_by="System Demo Seed",
                human_approved=True,
                notes="Initial Phase I software baseline check completed. Sensors configured with equipment-specific bounds.",
                outcome="VERIFIED",
            )
        )

    db.commit()
