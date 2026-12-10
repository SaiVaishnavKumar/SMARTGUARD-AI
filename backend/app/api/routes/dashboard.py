"""Dashboard KPI, telemetry trends, and system overview endpoints (/api/dashboard)."""

from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import (
    Alert,
    Device,
    DiagnosticEvent,
    Equipment,
    ModelRegistryEntry,
    RawMeasurement,
    SensorQualityEvent,
)

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(equipment_id: Optional[int] = None, limit: int = 40, db: Session = Depends(get_db)):
    equipments = db.query(Equipment).order_by(Equipment.id.asc()).all()
    total_equipment = len(equipments)
    healthy = sum(1 for e in equipments if e.health_status == "HEALTHY")
    warning = sum(1 for e in equipments if e.health_status == "WARNING")
    critical = sum(1 for e in equipments if e.health_status == "CRITICAL")

    open_alerts = db.query(Alert).filter(Alert.status != "RESOLVED").count()
    total_measurements = db.query(func.count(RawMeasurement.id)).scalar() or 0
    active_models = db.query(ModelRegistryEntry).filter(ModelRegistryEntry.is_active.is_(True)).all()

    trust_counts = {"ACCEPTABLE": 0, "DEGRADED": 0, "UNRELIABLE": 0}
    for e in equipments:
        trust_counts[e.trust_status] = trust_counts.get(e.trust_status, 0) + 1

    overall_trust_status = (
        "UNRELIABLE"
        if trust_counts["UNRELIABLE"] > 0
        else ("DEGRADED" if trust_counts["DEGRADED"] > 0 else "ACCEPTABLE")
    )

    target_eq_id = equipment_id or (equipments[0].id if equipments else None)
    trend_rows = []
    if target_eq_id is not None:
        rows = (
            db.query(RawMeasurement)
            .filter(RawMeasurement.equipment_id == target_eq_id)
            .order_by(RawMeasurement.recorded_at.desc(), RawMeasurement.id.desc())
            .limit(limit)
            .all()
        )
        for r in reversed(rows):
            trend_rows.append({
                "id": r.id,
                "recorded_at": r.recorded_at.isoformat(),
                "temperature": r.temperature,
                "vibration": r.vibration,
                "rpm": r.rpm,
                "current": r.current,
                "data_source": r.data_source,
                "label": r.label,
                "is_fault_injected": r.is_fault_injected,
            })

    recent_alerts = db.query(Alert).order_by(Alert.created_at.desc()).limit(8).all()
    recent_diagnostics = db.query(DiagnosticEvent).order_by(DiagnosticEvent.created_at.desc()).limit(8).all()
    recent_trust = db.query(SensorQualityEvent).order_by(SensorQualityEvent.assessed_at.desc()).limit(12).all()
    devices = db.query(Device).all()

    return {
        "kpis": {
            "total_equipment": total_equipment,
            "healthy_equipment": healthy,
            "warning_equipment": warning,
            "critical_equipment": critical,
            "active_alerts": open_alerts,
            "sensor_trust_status": overall_trust_status,
            "trust_distribution": trust_counts,
            "total_measurements": total_measurements,
            "active_models": [
                {"id": m.id, "model_name": m.model_name, "model_type": m.model_type, "version": m.version}
                for m in active_models
            ],
            "model_status": f"{len(active_models)} Active" if active_models else "Not Trained",
        },
        "health_distribution": [
            {"name": "Healthy", "value": healthy},
            {"name": "Warning", "value": warning},
            {"name": "Critical", "value": critical},
        ],
        "selected_equipment_id": target_eq_id,
        "telemetry_trends": trend_rows,
        "equipment_overview": [
            {
                "id": e.id,
                "equipment_code": e.equipment_code,
                "name": e.name,
                "equipment_type": e.equipment_type,
                "location": e.location,
                "operating_status": e.operating_status,
                "health_status": e.health_status,
                "trust_status": e.trust_status,
                "data_source_mode": e.data_source_mode,
                "last_updated_at": e.last_updated_at.isoformat() if e.last_updated_at else None,
            }
            for e in equipments
        ],
        "recent_alerts": [
            {
                "id": a.id,
                "equipment_id": a.equipment_id,
                "severity": a.severity,
                "category": a.category,
                "title": a.title,
                "status": a.status,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_alerts
        ],
        "recent_anomalies": [
            {
                "id": d.id,
                "equipment_id": d.equipment_id,
                "policy_mode": d.policy_mode,
                "outcome": d.outcome,
                "distinction_category": d.distinction_category,
                "overall_trust_status": d.overall_trust_status,
                "summary": d.summary,
                "created_at": d.created_at.isoformat(),
            }
            for d in recent_diagnostics
        ],
        "sensor_quality_summary": [
            {
                "equipment_id": t.equipment_id,
                "sensor_name": t.sensor_name,
                "quality_status": t.quality_status,
                "trust_score": t.trust_score,
                "fault_reason": t.fault_reason,
                "assessed_at": t.assessed_at.isoformat(),
            }
            for t in recent_trust
        ],
        "hardware_phase_status": {
            "phase": "PHASE_I_SOFTWARE_DEMO",
            "physical_hardware_connected": any(d.status == "CONNECTED" for d in devices),
            "registered_devices": len(devices),
        },
    }
