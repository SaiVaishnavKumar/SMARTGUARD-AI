"""Sensor Trust Intelligence and Fault Injection Lab endpoints."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_actor_label
from app.database.session import get_db
from app.models.entities import Equipment, FaultInjectionExperiment, RawMeasurement, SensorQualityEvent
from app.schemas.common import MessageResponse
from app.schemas.trust import (
    FaultInjectionExperimentRead,
    FaultInjectionRequest,
    SensorQualityEventRead,
    SensorTrustAssessmentResponse,
)
from app.sensor_trust.engine import assess_equipment_trust
from app.sensor_trust.fault_injector import run_fault_injection
from app.services.audit import record_audit

trust_router = APIRouter(prefix="/api/sensor-trust", tags=["Sensor Trust"])
fault_router = APIRouter(prefix="/api/fault-injection", tags=["Fault Injection Lab"])


@trust_router.get("/assess/{equipment_id}", response_model=SensorTrustAssessmentResponse)
def assess_equipment_sensor_trust(
    equipment_id: int,
    window_size: int = 25,
    persist: bool = True,
    db: Session = Depends(get_db),
):
    eq = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    res = assess_equipment_trust(db, eq, window_size=window_size, persist_events=persist)
    if persist:
        db.commit()
    return res


@trust_router.get("/events", response_model=list[SensorQualityEventRead])
def list_sensor_quality_events(
    equipment_id: Optional[int] = None,
    limit: int = 60,
    db: Session = Depends(get_db),
):
    q = db.query(SensorQualityEvent)
    if equipment_id is not None:
        q = q.filter(SensorQualityEvent.equipment_id == equipment_id)
    return q.order_by(SensorQualityEvent.assessed_at.desc(), SensorQualityEvent.id.desc()).limit(limit).all()


@fault_router.get("/experiments", response_model=list[FaultInjectionExperimentRead])
def list_fault_experiments(equipment_id: Optional[int] = None, limit: int = 30, db: Session = Depends(get_db)):
    q = db.query(FaultInjectionExperiment)
    if equipment_id is not None:
        q = q.filter(FaultInjectionExperiment.equipment_id == equipment_id)
    return q.order_by(FaultInjectionExperiment.created_at.desc()).limit(limit).all()


@fault_router.post("/inject", response_model=FaultInjectionExperimentRead)
def inject_fault(
    payload: FaultInjectionRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    eq = db.query(Equipment).filter(Equipment.id == payload.equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    exp = run_fault_injection(
        db=db,
        equipment=eq,
        sensor_channel=payload.sensor_channel,
        fault_type=payload.fault_type,
        intensity=payload.intensity,
        duration_seconds=payload.duration_seconds,
        record_count=payload.record_count,
        persist_to_measurements=payload.persist_to_measurements,
    )
    record_audit(
        db,
        actor=actor,
        action="FAULT_INJECTION",
        entity_type="FaultInjectionExperiment",
        entity_id=exp.id,
        details={"fault_type": payload.fault_type, "channel": payload.sensor_channel, "result": exp.detection_result},
    )
    db.commit()
    db.refresh(exp)
    return exp


@fault_router.post("/reset/{equipment_id}", response_model=MessageResponse)
def reset_injected_faults(
    equipment_id: int,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    eq = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    deleted = (
        db.query(RawMeasurement)
        .filter(RawMeasurement.equipment_id == equipment_id, RawMeasurement.is_fault_injected.is_(True))
        .delete()
    )
    trust = assess_equipment_trust(db, eq, window_size=25, persist_events=True)
    record_audit(db, actor=actor, action="FAULT_INJECTION_RESET", entity_type="Equipment", entity_id=equipment_id, details={"removed_rows": deleted})
    db.commit()
    return MessageResponse(
        message=f"Removed {deleted} software-injected fault measurements and restored trust status to {trust['overall_trust_status']}.",
        detail={"removed_rows": deleted, "overall_trust_status": trust["overall_trust_status"]},
    )
