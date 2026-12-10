"""Comprehensive SMARTGUARD AI Acceptance, API Integration, and ML Evaluation Tests."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.security import get_password_hash
from app.database.session import Base, SessionLocal, engine
from app.main import create_app
from app.models.entities import Device, Equipment
from app.services.seed import seed_demo_environment


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_environment(db)
    finally:
        db.close()

    app = create_app()
    with TestClient(app) as c:
        yield c


def test_health_and_dashboard_summary(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    dash = client.get("/api/dashboard/summary")
    assert dash.status_code == 200
    data = dash.json()
    assert data["kpis"]["total_equipment"] >= 3
    assert data["hardware_phase_status"]["physical_hardware_connected"] is False

    copilot_status = client.get("/api/knowledge/status")
    assert copilot_status.status_code == 200
    assert copilot_status.json()["mode"] in ("LLM", "LOCAL_RETRIEVAL", "CONFIGURATION_REQUIRED")
    assert "api_key" not in copilot_status.text.lower()


def test_01_add_equipment_and_configure_sensors(client: TestClient):
    payload = {
        "equipment_code": "SG-TEST-CONV-01",
        "name": "Conveyor Gearbox Drive",
        "equipment_type": "Gearbox Assembly",
        "location": "Line 4",
        "sampling_frequency_hz": 2.0,
        "sensors": [
            {
                "channel_name": "temperature",
                "display_name": "Gearbox Oil Temp",
                "unit": "C",
                "min_expected": 20.0,
                "max_expected": 95.0,
                "warning_threshold": 75.0,
                "critical_threshold": 88.0,
                "sampling_frequency_hz": 1.0,
                "resolution": 0.1,
                "max_rate_of_change": 10.0,
                "is_critical": True,
            },
            {
                "channel_name": "vibration",
                "display_name": "Gear Mesh Vibration",
                "unit": "g",
                "min_expected": 0.01,
                "max_expected": 1.5,
                "warning_threshold": 0.6,
                "critical_threshold": 1.0,
                "sampling_frequency_hz": 50.0,
                "resolution": 0.002,
                "max_rate_of_change": 2.0,
                "is_critical": True,
            },
        ],
    }
    res = client.post("/api/equipment", json=payload)
    assert res.status_code == 201
    eq = res.json()
    assert eq["equipment_code"] == "SG-TEST-CONV-01"
    assert len(eq["sensors"]) == 2


def test_02_manual_sensor_input_persists(client: TestClient):
    eq_list = client.get("/api/equipment").json()
    motor1 = next(e for e in eq_list if e["equipment_code"] == "SG-MOTOR-001")

    res = client.post(
        "/api/measurements/manual",
        json={
            "equipment_id": motor1["id"],
            "temperature": 44.2,
            "vibration": 0.18,
            "rpm": 1455.0,
            "current": 1.92,
            "data_source": "MANUAL",
            "run_assessment": True,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["measurement"]["data_source"] == "MANUAL"
    assert body["measurement"]["temperature"] == 44.2
    assert body["trust_assessment"]["overall_trust_status"] in ("ACCEPTABLE", "DEGRADED", "UNRELIABLE")


def test_03_csv_upload_accepted_and_rejected_records(client: TestClient):
    eq_list = client.get("/api/equipment").json()
    motor1 = next(e for e in eq_list if e["equipment_code"] == "SG-MOTOR-001")

    csv_content = (
        "timestamp,temp,vib,rpm,curr,label\n"
        "2026-12-10T10:00:00Z,42.5,0.16,1450,1.85,NORMAL\n"
        "2026-12-10T10:00:05Z,43.0,0.17,1452,1.86,NORMAL\n"
        "2026-12-10T10:00:10Z,BAD_NUMBER,0.17,1452,1.86,NORMAL\n"
        "2026-12-10T10:00:15Z,43.5,0.18,-100,1.88,NORMAL\n"
    ).encode("utf-8")

    prev = client.post(
        "/api/datasets/preview-csv",
        files={"file": ("test_upload.csv", csv_content, "text/csv")},
    )
    assert prev.status_code == 200
    assert prev.json()["total_rows"] == 4

    mapping_json = '{"temperature":"temp","vibration":"vib","rpm":"rpm","current":"curr","timestamp":"timestamp","label":"label"}'
    imp = client.post(
        "/api/datasets/import-csv",
        data={"equipment_id": str(motor1["id"]), "column_mapping_json": mapping_json, "dataset_name": "Unit Test CSV"},
        files={"file": ("test_upload.csv", csv_content, "text/csv")},
    )
    assert imp.status_code == 200
    result = imp.json()
    assert result["accepted_count"] == 2
    assert result["rejected_count"] == 2
    assert len(result["rejected_rows"]) == 2


def test_public_dataset_ai4i_fidelity(client: TestClient):
    eq_list = client.get("/api/equipment").json()
    motor1 = next(e for e in eq_list if e["equipment_code"] == "SG-MOTOR-001")

    res = client.post(
        "/api/datasets/import-public",
        json={"dataset_kind": "AI4I_2020", "equipment_id": motor1["id"], "row_limit": 25},
    )
    assert res.status_code == 201
    ds = res.json()
    assert "vibration" not in ds["available_channels"]

    # Confirm vibration is strictly NULL on AI4I records
    meas = client.get(f"/api/measurements?equipment_id={motor1['id']}&data_source=PUBLIC_DATASET&limit=10").json()
    assert len(meas) > 0
    assert all(m["vibration"] is None for m in meas)


def test_04_demo_replay_changes_readings(client: TestClient):
    eq_list = client.get("/api/equipment").json()
    pump = next(e for e in eq_list if e["equipment_code"] == "SG-PUMP-001")

    start = client.post(
        "/api/replay/start",
        json={"equipment_id": pump["id"], "scenario": "abnormal_vibration", "speed_multiplier": 2.0, "batch_size": 3},
    )
    assert start.status_code == 200
    assert start.json()["state"]["status"] == "RUNNING"
    assert len(start.json()["generated"]) == 3
    assert start.json()["generated"][0]["data_source"] == "REPLAY"
    assert start.json()["generated"][0]["original_timestamp"] is not None
    assert start.json()["generated"][0]["replay_timestamp"] is not None

    step = client.post(f"/api/replay/step/{pump['id']}?batch_size=2")
    assert step.status_code == 200
    assert len(step.json()["generated"]) == 2

    client.post(f"/api/replay/stop/{pump['id']}")


def test_05_06_07_08_fault_injection_trust_gating_and_shap_explanations(client: TestClient):
    eq_list = client.get("/api/equipment").json()
    motor1 = next(e for e in eq_list if e["equipment_code"] == "SG-MOTOR-001")

    # Reset any prior injected faults and run clean ML diagnostics (TEST 6 & TEST 8)
    client.post(f"/api/fault-injection/reset/{motor1['id']}")
    # Ensure clean demo readings across the full 15-sample window
    for i in range(15):
        client.post(
            "/api/measurements/manual",
            json={
                "equipment_id": motor1["id"],
                "temperature": 42.0 + i * 0.05,
                "vibration": 0.17 + (i % 3) * 0.005,
                "rpm": 1450.0 + (i % 4),
                "current": 1.85 + (i % 2) * 0.01,
                "data_source": "DEMO",
                "run_assessment": False,
            },
        )

    train_res = client.post(
        "/api/ml/train",
        json={"equipment_id": motor1["id"], "model_type": "ISOLATION_FOREST", "contamination": 0.1},
    )
    assert train_res.status_code == 200

    diag_clean = client.post(
        "/api/diagnostics/run",
        json={"equipment_id": motor1["id"], "policy_mode": "TRUST_GATED_ML", "window_size": 15},
    )
    assert diag_clean.status_code == 200
    body_clean = diag_clean.json()
    assert body_clean["diagnostic"]["outcome"] in ("NORMAL", "MACHINE_ANOMALY")
    assert len(body_clean["explanations"]["ranked_features"]) > 0  # TEST 8: feature contributions present

    # TEST 5: Inject DROPOUT fault on critical vibration channel
    inj = client.post(
        "/api/fault-injection/inject",
        json={
            "equipment_id": motor1["id"],
            "sensor_channel": "vibration",
            "fault_type": "DROPOUT",
            "intensity": 1.0,
            "duration_seconds": 30,
            "record_count": 20,
            "persist_to_measurements": True,
        },
    )
    assert inj.status_code == 200
    exp = inj.json()
    assert exp["trust_after"] < exp["trust_before"]
    assert exp["detection_result"].startswith("DETECTED")

    # TEST 7: Run TRUST_GATED_ML while critical sensor is unreliable -> MUST ABSTAIN
    diag_fault = client.post(
        "/api/diagnostics/run",
        json={"equipment_id": motor1["id"], "policy_mode": "TRUST_GATED_ML", "window_size": 20},
    )
    assert diag_fault.status_code == 200
    d_body = diag_fault.json()
    assert d_body["diagnostic"]["outcome"] == "SENSOR_FAULT_ABSTAIN"
    assert d_body["prediction"]["decision"] == "ABSTAIN"
    assert len(d_body["diagnostic"]["sensor_fault_reasons"]) > 0

    # Clean up injected faults afterwards
    client.post(f"/api/fault-injection/reset/{motor1['id']}")


def test_09_maintenance_copilot_rag_citations(client: TestClient):
    eq_list = client.get("/api/equipment").json()
    motor1 = next(e for e in eq_list if e["equipment_code"] == "SG-MOTOR-001")

    res = client.post(
        "/api/knowledge/query",
        json={
            "query": "High bearing vibration and elevated motor winding temperature inspection steps",
            "equipment_id": motor1["id"],
            "top_k": 3,
        },
    )
    assert res.status_code == 200
    ans = res.json()
    structured = ans["structured_response"]
    assert len(structured["supporting_documents"]) > 0
    assert ans["human_review_required"] is True
    assert "observed_evidence" in structured


def test_10_create_acknowledge_resolve_alert(client: TestClient):
    eq_list = client.get("/api/equipment").json()
    motor1 = next(e for e in eq_list if e["equipment_code"] == "SG-MOTOR-001")

    created = client.post(
        "/api/alerts",
        json={
            "equipment_id": motor1["id"],
            "sensor_name": "vibration",
            "severity": "WARNING",
            "category": "MACHINE_ANOMALY",
            "title": "Test Bearing Vibration Warning",
            "message": "RMS vibration exceeded warning threshold during acceptance test.",
            "triggering_measurements": {"vibration": 0.56},
        },
    )
    assert created.status_code == 201
    alert_id = created.json()["id"]

    ack = client.post(
        f"/api/alerts/{alert_id}/acknowledge",
        json={"assigned_to": "Test Technician", "maintenance_notes": "Scheduled stethoscope check"},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKNOWLEDGED"

    res = client.post(
        f"/api/alerts/{alert_id}/resolve",
        json={"maintenance_notes": "Coupling alignment verified and resolved."},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "RESOLVED"


def test_11_comparative_evaluation_metrics_and_exports(client: TestClient):
    eq_list = client.get("/api/equipment").json()
    motor2 = next(e for e in eq_list if e["equipment_code"] == "SG-MOTOR-002")

    ev = client.post(
        "/api/reports/evaluate",
        json={"equipment_id": motor2["id"], "sample_limit": 100},
    )
    assert ev.status_code == 200
    rep = ev.json()
    assert "threshold_only" in rep["comparison_metrics"]
    assert "ml_only" in rep["comparison_metrics"]
    assert "trust_gated_ml" in rep["comparison_metrics"]
    assert rep["sample_count"] >= 10

    csv_resp = client.get(f"/api/reports/{rep['id']}/export/csv")
    assert csv_resp.status_code == 200
    assert "SMARTGUARD AI Comparative Evaluation Report" in csv_resp.text

    pdf_resp = client.get(f"/api/reports/{rep['id']}/export/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content[:4] == b"%PDF"


def test_phase2_esp32_ingestion_security_and_sequence(client: TestClient):
    # Invalid token rejected
    bad = client.post(
        "/api/devices/ingest",
        headers={"X-Device-Token": "wrong-token"},
        json={
            "device_id": "SG-ESP32-001",
            "sequence_number": 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "firmware_version": "1.0.0",
            "temperature": 41.2,
            "vibration": 0.17,
            "rpm": 1460,
            "current": 1.88,
        },
    )
    assert bad.status_code == 401

    good = client.post(
        "/api/devices/ingest",
        headers={"X-Device-Token": "esp32-dev-token-001"},
        json={
            "device_id": "SG-ESP32-001",
            "sequence_number": 101,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "firmware_version": "1.0.0",
            "temperature": 41.2,
            "vibration": 0.17,
            "rpm": 1460,
            "current": 1.88,
        },
    )
    assert good.status_code == 200
    assert good.json()["status"] == "INGESTED"

    # Duplicate sequence number rejected
    dup = client.post(
        "/api/devices/ingest",
        headers={"X-Device-Token": "esp32-dev-token-001"},
        json={
            "device_id": "SG-ESP32-001",
            "sequence_number": 101,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "firmware_version": "1.0.0",
            "temperature": 41.2,
            "vibration": 0.17,
            "rpm": 1460,
            "current": 1.88,
        },
    )
    assert dup.status_code == 409


def test_12_persistence_across_app_restart(client: TestClient):
    # Verify equipment created in test_01 persists in a freshly constructed FastAPI app instance
    new_app = create_app()
    with TestClient(new_app) as restarted_client:
        eqs = restarted_client.get("/api/equipment").json()
        codes = {e["equipment_code"] for e in eqs}
        assert "SG-TEST-CONV-01" in codes
        assert "SG-MOTOR-001" in codes
