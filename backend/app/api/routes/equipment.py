"""Equipment Registry and Sensor Channel Configuration endpoints (/api/equipment, /api/sensors)."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_actor_label
from app.database.session import get_db
from app.models.entities import Alert, DiagnosticEvent, Equipment, MaintenanceLog, RawMeasurement, SensorDefinition
from app.schemas.common import MessageResponse
from app.schemas.equipment import (
    EquipmentCreate,
    EquipmentRead,
    EquipmentUpdate,
    SensorDefinitionCreate,
    SensorDefinitionRead,
    SensorDefinitionUpdate,
)
from app.services.audit import record_audit

equipment_router = APIRouter(prefix="/api/equipment", tags=["Equipment Registry"])
sensors_router = APIRouter(prefix="/api/sensors", tags=["Sensor Channels"])


@equipment_router.get("", response_model=list[EquipmentRead])
def list_equipment(db: Session = Depends(get_db)):
    return (
        db.query(Equipment)
        .options(selectinload(Equipment.sensors))
        .order_by(Equipment.id.asc())
        .all()
    )


@equipment_router.post("", response_model=EquipmentRead, status_code=status.HTTP_201_CREATED)
def create_equipment(
    payload: EquipmentCreate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    if db.query(Equipment).filter(Equipment.equipment_code == payload.equipment_code).first():
        raise HTTPException(status_code=400, detail=f"Equipment code '{payload.equipment_code}' already exists.")

    eq = Equipment(
        equipment_code=payload.equipment_code,
        name=payload.name,
        equipment_type=payload.equipment_type,
        location=payload.location,
        description=payload.description,
        operating_status=payload.operating_status,
        sampling_frequency_hz=payload.sampling_frequency_hz,
        data_source_mode=payload.data_source_mode,
        last_updated_at=datetime.now(timezone.utc),
    )
    db.add(eq)
    db.flush()

    default_sensors = payload.sensors or []
    for s in default_sensors:
        db.add(
            SensorDefinition(
                equipment_id=eq.id,
                channel_name=s.channel_name,
                display_name=s.display_name,
                unit=s.unit,
                min_expected=s.min_expected,
                max_expected=s.max_expected,
                warning_threshold=s.warning_threshold,
                critical_threshold=s.critical_threshold,
                sampling_frequency_hz=s.sampling_frequency_hz,
                resolution=s.resolution,
                max_rate_of_change=s.max_rate_of_change,
                is_critical=s.is_critical,
                is_active=s.is_active,
            )
        )

    record_audit(db, actor=actor, action="EQUIPMENT_CREATE", entity_type="Equipment", entity_id=eq.id, details={"code": eq.equipment_code})
    db.commit()
    return (
        db.query(Equipment)
        .options(selectinload(Equipment.sensors))
        .filter(Equipment.id == eq.id)
        .first()
    )


@equipment_router.get("/{equipment_id}", response_model=EquipmentRead)
def get_equipment(equipment_id: int, db: Session = Depends(get_db)):
    eq = (
        db.query(Equipment)
        .options(selectinload(Equipment.sensors))
        .filter(Equipment.id == equipment_id)
        .first()
    )
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    return eq


@equipment_router.put("/{equipment_id}", response_model=EquipmentRead)
def update_equipment(
    equipment_id: int,
    payload: EquipmentUpdate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    eq = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(eq, field, value)
    eq.last_updated_at = datetime.now(timezone.utc)
    record_audit(db, actor=actor, action="EQUIPMENT_UPDATE", entity_type="Equipment", entity_id=eq.id)
    db.commit()
    return (
        db.query(Equipment)
        .options(selectinload(Equipment.sensors))
        .filter(Equipment.id == equipment_id)
        .first()
    )


@equipment_router.delete("/{equipment_id}", response_model=MessageResponse)
def delete_equipment(
    equipment_id: int,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    eq = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    code = eq.equipment_code
    db.delete(eq)
    record_audit(db, actor=actor, action="EQUIPMENT_DELETE", entity_type="Equipment", entity_id=equipment_id, details={"code": code})
    db.commit()
    return MessageResponse(message=f"Equipment {code} deleted")


@equipment_router.get("/{equipment_id}/history")
def get_equipment_history(equipment_id: int, db: Session = Depends(get_db)):
    eq = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    measurements = (
        db.query(RawMeasurement)
        .filter(RawMeasurement.equipment_id == equipment_id)
        .order_by(RawMeasurement.recorded_at.desc())
        .limit(40)
        .all()
    )
    diagnostics = (
        db.query(DiagnosticEvent)
        .filter(DiagnosticEvent.equipment_id == equipment_id)
        .order_by(DiagnosticEvent.created_at.desc())
        .limit(15)
        .all()
    )
    alerts = (
        db.query(Alert)
        .filter(Alert.equipment_id == equipment_id)
        .order_by(Alert.created_at.desc())
        .limit(15)
        .all()
    )
    logs = (
        db.query(MaintenanceLog)
        .filter(MaintenanceLog.equipment_id == equipment_id)
        .order_by(MaintenanceLog.created_at.desc())
        .limit(15)
        .all()
    )
    return {
        "equipment_code": eq.equipment_code,
        "measurements_count": db.query(RawMeasurement).filter(RawMeasurement.equipment_id == equipment_id).count(),
        "recent_measurements": [
            {
                "id": m.id,
                "recorded_at": m.recorded_at.isoformat(),
                "temperature": m.temperature,
                "vibration": m.vibration,
                "rpm": m.rpm,
                "current": m.current,
                "data_source": m.data_source,
                "label": m.label,
            }
            for m in measurements
        ],
        "recent_diagnostics": [
            {
                "id": d.id,
                "outcome": d.outcome,
                "distinction_category": d.distinction_category,
                "summary": d.summary,
                "created_at": d.created_at.isoformat(),
            }
            for d in diagnostics
        ],
        "recent_alerts": [
            {"id": a.id, "title": a.title, "severity": a.severity, "status": a.status, "created_at": a.created_at.isoformat()}
            for a in alerts
        ],
        "maintenance_logs": [
            {"id": l.id, "action_type": l.action_type, "performed_by": l.performed_by, "notes": l.notes, "created_at": l.created_at.isoformat()}
            for l in logs
        ],
    }


@sensors_router.get("", response_model=list[SensorDefinitionRead])
def list_sensors(equipment_id: int | None = None, db: Session = Depends(get_db)):
    q = db.query(SensorDefinition)
    if equipment_id is not None:
        q = q.filter(SensorDefinition.equipment_id == equipment_id)
    return q.order_by(SensorDefinition.id.asc()).all()


@sensors_router.post("", response_model=SensorDefinitionRead, status_code=status.HTTP_201_CREATED)
def create_sensor(
    payload: SensorDefinitionCreate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    if not payload.equipment_id or not db.query(Equipment).filter(Equipment.id == payload.equipment_id).first():
        raise HTTPException(status_code=404, detail="Target equipment not found")
    existing = (
        db.query(SensorDefinition)
        .filter(
            SensorDefinition.equipment_id == payload.equipment_id,
            SensorDefinition.channel_name == payload.channel_name,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail=f"Channel '{payload.channel_name}' already exists for this equipment.")
    sensor = SensorDefinition(**payload.model_dump())
    db.add(sensor)
    db.flush()
    record_audit(db, actor=actor, action="SENSOR_CREATE", entity_type="SensorDefinition", entity_id=sensor.id)
    db.commit()
    db.refresh(sensor)
    return sensor


@sensors_router.put("/{sensor_id}", response_model=SensorDefinitionRead)
def update_sensor(
    sensor_id: int,
    payload: SensorDefinitionUpdate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    sensor = db.query(SensorDefinition).filter(SensorDefinition.id == sensor_id).first()
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor definition not found")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(sensor, field, val)
    record_audit(db, actor=actor, action="SENSOR_UPDATE", entity_type="SensorDefinition", entity_id=sensor.id)
    db.commit()
    db.refresh(sensor)
    return sensor


@sensors_router.delete("/{sensor_id}", response_model=MessageResponse)
def delete_sensor(sensor_id: int, db: Session = Depends(get_db), actor: str = Depends(get_actor_label)):
    sensor = db.query(SensorDefinition).filter(SensorDefinition.id == sensor_id).first()
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor definition not found")
    db.delete(sensor)
    record_audit(db, actor=actor, action="SENSOR_DELETE", entity_type="SensorDefinition", entity_id=sensor_id)
    db.commit()
    return MessageResponse(message="Sensor channel removed")
