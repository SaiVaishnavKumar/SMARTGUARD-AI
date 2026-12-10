"""Alerts management, Comparative Evaluation Reports, and Phase II ESP32 Device Ingestion endpoints."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_actor_label
from app.core.security import get_password_hash, verify_password
from app.database.session import get_db
from app.models.entities import Alert, Device, Equipment, EvaluationReportRun, MaintenanceLog, RawMeasurement, SensorDefinition
from app.schemas.rag_maintenance import (
    AlertActionRequest,
    AlertCreate,
    AlertRead,
    ComparativeEvaluationRequest,
    DeviceCreate,
    DeviceRead,
    DeviceTelemetryPayload,
    EvaluationReportRunRead,
)
from app.sensor_trust.engine import assess_equipment_trust
from app.services.audit import record_audit
from app.services.evaluation import export_evaluation_csv, export_evaluation_pdf, run_comparative_evaluation

alerts_router = APIRouter(prefix="/api/alerts", tags=["Alerts"])
reports_router = APIRouter(prefix="/api/reports", tags=["Reports & Evaluation"])
devices_router = APIRouter(prefix="/api/devices", tags=["Phase II ESP32 Devices"])


@alerts_router.get("", response_model=list[AlertRead])
def list_alerts(
    equipment_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    limit: int = 80,
    db: Session = Depends(get_db),
):
    q = db.query(Alert)
    if equipment_id is not None:
        q = q.filter(Alert.equipment_id == equipment_id)
    if status_filter:
        q = q.filter(Alert.status == status_filter)
    return q.order_by(Alert.created_at.desc()).limit(limit).all()


@alerts_router.post("", response_model=AlertRead, status_code=status.HTTP_201_CREATED)
def create_alert(
    payload: AlertCreate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    if not db.query(Equipment).filter(Equipment.id == payload.equipment_id).first():
        raise HTTPException(status_code=404, detail="Equipment not found")
    alert = Alert(**payload.model_dump(), status="OPEN", resolution_history=[])
    db.add(alert)
    db.flush()
    record_audit(db, actor=actor, action="ALERT_CREATE", entity_type="Alert", entity_id=alert.id)
    db.commit()
    db.refresh(alert)
    return alert


@alerts_router.post("/{alert_id}/acknowledge", response_model=AlertRead)
def acknowledge_alert(
    alert_id: int,
    payload: AlertActionRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    now = datetime.now(timezone.utc)
    alert.status = "ACKNOWLEDGED"
    alert.acknowledged_at = now
    if payload.assigned_to:
        alert.assigned_to = payload.assigned_to
    if payload.maintenance_notes:
        alert.maintenance_notes = payload.maintenance_notes
    hist = list(alert.resolution_history or [])
    hist.append({
        "action": "ACKNOWLEDGED",
        "actor": payload.actor or actor,
        "notes": payload.maintenance_notes or "Alert acknowledged for inspection.",
        "timestamp": now.isoformat(),
    })
    alert.resolution_history = hist
    record_audit(db, actor=payload.actor or actor, action="ALERT_ACKNOWLEDGE", entity_type="Alert", entity_id=alert.id)
    db.commit()
    db.refresh(alert)
    return alert


@alerts_router.post("/{alert_id}/resolve", response_model=AlertRead)
def resolve_alert(
    alert_id: int,
    payload: AlertActionRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    now = datetime.now(timezone.utc)
    alert.status = "RESOLVED"
    alert.resolved_at = now
    if payload.assigned_to:
        alert.assigned_to = payload.assigned_to
    if payload.maintenance_notes:
        alert.maintenance_notes = payload.maintenance_notes
    hist = list(alert.resolution_history or [])
    hist.append({
        "action": "RESOLVED",
        "actor": payload.actor or actor,
        "notes": payload.maintenance_notes or "Inspection completed and alert resolved.",
        "timestamp": now.isoformat(),
    })
    alert.resolution_history = hist

    db.add(
        MaintenanceLog(
            equipment_id=alert.equipment_id,
            alert_id=alert.id,
            action_type="ALERT_RESOLUTION",
            performed_by=payload.actor or actor,
            human_approved=True,
            notes=payload.maintenance_notes or f"Resolved alert: {alert.title}",
            outcome="RESOLVED",
        )
    )
    record_audit(db, actor=payload.actor or actor, action="ALERT_RESOLVE", entity_type="Alert", entity_id=alert.id)
    db.commit()
    db.refresh(alert)
    return alert


@reports_router.get("", response_model=list[EvaluationReportRunRead])
def list_evaluation_reports(db: Session = Depends(get_db)):
    return db.query(EvaluationReportRun).order_by(EvaluationReportRun.created_at.desc()).limit(20).all()


@reports_router.post("/evaluate", response_model=EvaluationReportRunRead)
def run_evaluation(
    payload: ComparativeEvaluationRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    try:
        report = run_comparative_evaluation(
            db=db,
            equipment_id=payload.equipment_id,
            dataset_id=payload.dataset_id,
            sample_limit=payload.sample_limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(db, actor=actor, action="COMPARATIVE_EVALUATION", entity_type="EvaluationReportRun", entity_id=report.id)
    db.commit()
    db.refresh(report)
    return report


@reports_router.get("/{report_id}/export/csv")
def export_report_csv(report_id: int, db: Session = Depends(get_db)):
    report = db.query(EvaluationReportRun).filter(EvaluationReportRun.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Evaluation report not found")
    csv_text = export_evaluation_csv(report)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=smartguard_evaluation_{report_id}.csv"},
    )


@reports_router.get("/{report_id}/export/pdf")
def export_report_pdf(report_id: int, db: Session = Depends(get_db)):
    report = db.query(EvaluationReportRun).filter(EvaluationReportRun.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Evaluation report not found")
    pdf_bytes = export_evaluation_pdf(report)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=smartguard_evaluation_{report_id}.pdf"},
    )


@devices_router.get("", response_model=list[DeviceRead])
def list_devices(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    devices = db.query(Device).order_by(Device.id.asc()).all()
    changed = False
    for d in devices:
        if d.last_heartbeat_at:
            hb = d.last_heartbeat_at if d.last_heartbeat_at.tzinfo else d.last_heartbeat_at.replace(tzinfo=timezone.utc)
            age = (now - hb).total_seconds()
            new_status = "CONNECTED" if age <= 60 else ("STALE" if age <= 300 else "OFFLINE")
            if d.status != new_status:
                d.status = new_status
                changed = True
    if changed:
        db.commit()
    return devices


@devices_router.post("", response_model=DeviceRead, status_code=status.HTTP_201_CREATED)
def register_device(
    payload: DeviceCreate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    if db.query(Device).filter(Device.device_id == payload.device_id).first():
        raise HTTPException(status_code=400, detail="Device ID already registered")
    dev = Device(
        device_id=payload.device_id,
        equipment_id=payload.equipment_id,
        hardware_type=payload.hardware_type,
        firmware_version=payload.firmware_version,
        auth_token_hash=get_password_hash(payload.auth_token),
        status="OFFLINE",
        phase_label="PHASE_II_HARDWARE_READY",
        sensor_mapping=payload.sensor_mapping,
    )
    db.add(dev)
    db.flush()
    record_audit(db, actor=actor, action="DEVICE_REGISTER", entity_type="Device", entity_id=dev.id)
    db.commit()
    db.refresh(dev)
    return dev


@devices_router.post("/ingest")
def ingest_device_telemetry(
    payload: DeviceTelemetryPayload,
    x_device_token: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Modular Phase II HTTPS ingestion endpoint for authenticated ESP32 packets."""
    dev = db.query(Device).filter(Device.device_id == payload.device_id).first()
    if not dev:
        raise HTTPException(status_code=404, detail="Unknown device_id")
    if not x_device_token or not verify_password(x_device_token, dev.auth_token_hash):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Device-Token")

    if dev.last_sequence_number is not None and payload.sequence_number <= dev.last_sequence_number:
        raise HTTPException(
            status_code=409,
            detail=f"Duplicate or out-of-order sequence_number={payload.sequence_number} (last={dev.last_sequence_number})",
        )

    now = datetime.now(timezone.utc)
    ts = payload.timestamp if payload.timestamp.tzinfo else payload.timestamp.replace(tzinfo=timezone.utc)
    if ts > now + timedelta(minutes=5):
        raise HTTPException(status_code=422, detail="Packet timestamp cannot be far in the future.")

    if not dev.equipment_id:
        raise HTTPException(status_code=400, detail="Device is not assigned to an Equipment asset.")
    eq = db.query(Equipment).filter(Equipment.id == dev.equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Assigned equipment not found")

    # Validate numeric ranges against SensorDefinition bounds
    sensors = {s.channel_name: s for s in db.query(SensorDefinition).filter(SensorDefinition.equipment_id == eq.id).all()}
    for ch in ("temperature", "vibration", "rpm", "current"):
        val = getattr(payload, ch)
        if val is not None and ch in sensors:
            sdef = sensors[ch]
            span = max(sdef.max_expected - sdef.min_expected, 1.0)
            if val < sdef.min_expected - span * 2.0 or val > sdef.max_expected + span * 2.0:
                raise HTTPException(status_code=422, detail=f"Channel '{ch}' value {val} outside plausible hardware envelope.")

    m = RawMeasurement(
        equipment_id=eq.id,
        device_id=dev.id,
        data_source="DEVICE_ESP32",
        recorded_at=ts,
        original_timestamp=ts,
        sequence_number=payload.sequence_number,
        temperature=payload.temperature,
        vibration=payload.vibration,
        rpm=payload.rpm,
        current=payload.current,
        extra_channels={"firmware_version": payload.firmware_version, "units": payload.units},
        is_validated=True,
    )
    db.add(m)
    dev.last_sequence_number = payload.sequence_number
    dev.last_heartbeat_at = now
    dev.firmware_version = payload.firmware_version
    dev.status = "CONNECTED"
    eq.data_source_mode = "DEVICE_ESP32"
    eq.last_updated_at = now
    db.flush()

    trust = assess_equipment_trust(db, eq, window_size=20, persist_events=True)
    db.commit()
    return {
        "status": "INGESTED",
        "device_id": dev.device_id,
        "sequence_number": payload.sequence_number,
        "measurement_id": m.id,
        "trust_status": trust["overall_trust_status"],
    }
