"""ML Training, Model Registry, Trust-Gated Diagnostics, and Explainability endpoints."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_actor_label
from app.database.session import get_db
from app.diagnostics.engine import run_diagnostic_pipeline
from app.ml.engine import train_model_pipeline
from app.models.entities import DiagnosticEvent, Equipment, ModelRegistryEntry, ModelTrainingRun, Prediction
from app.schemas.common import MessageResponse
from app.schemas.ml_diagnostics import (
    DiagnosticEventRead,
    DiagnosticRunRequest,
    DiagnosticRunResponse,
    ModelRegistryRead,
    ModelTrainingRunRead,
    PredictionRead,
    TrainModelRequest,
)
from app.services.audit import record_audit

ml_router = APIRouter(prefix="/api/ml", tags=["Machine Learning"])
diagnostics_router = APIRouter(prefix="/api/diagnostics", tags=["Trust-Gated Diagnostics"])
models_router = APIRouter(prefix="/api/models", tags=["Model Registry"])


@ml_router.post("/train")
def train_model(
    payload: TrainModelRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    try:
        model_entry, run = train_model_pipeline(
            db=db,
            model_type=payload.model_type,
            equipment_id=payload.equipment_id,
            dataset_id=payload.dataset_id,
            requested_features=payload.feature_columns,
            contamination=payload.contamination,
            split_strategy=payload.split_strategy,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    record_audit(
        db,
        actor=actor,
        action="ML_TRAIN",
        entity_type="ModelRegistryEntry",
        entity_id=model_entry.id,
        details={"model_type": model_entry.model_type, "version": model_entry.version},
    )
    db.commit()
    db.refresh(model_entry)
    db.refresh(run)
    return {
        "model": ModelRegistryRead.model_validate(model_entry),
        "training_run": ModelTrainingRunRead.model_validate(run),
    }


@ml_router.get("/training-runs", response_model=list[ModelTrainingRunRead])
def list_training_runs(limit: int = 30, db: Session = Depends(get_db)):
    return db.query(ModelTrainingRun).order_by(ModelTrainingRun.created_at.desc()).limit(limit).all()


@models_router.get("", response_model=list[ModelRegistryRead])
def list_models(db: Session = Depends(get_db)):
    return db.query(ModelRegistryEntry).order_by(ModelRegistryEntry.created_at.desc()).all()


@models_router.post("/{model_id}/activate", response_model=MessageResponse)
def activate_model(model_id: int, db: Session = Depends(get_db), actor: str = Depends(get_actor_label)):
    target = db.query(ModelRegistryEntry).filter(ModelRegistryEntry.id == model_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Model not found")
    db.query(ModelRegistryEntry).filter(ModelRegistryEntry.model_type == target.model_type).update({"is_active": False})
    target.is_active = True
    record_audit(db, actor=actor, action="MODEL_ACTIVATE", entity_type="ModelRegistryEntry", entity_id=target.id)
    db.commit()
    return MessageResponse(message=f"Activated {target.model_name} ({target.version})")


@diagnostics_router.post("/run", response_model=DiagnosticRunResponse)
def run_diagnostics(
    payload: DiagnosticRunRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    eq = db.query(Equipment).filter(Equipment.id == payload.equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    res = run_diagnostic_pipeline(
        db=db,
        equipment=eq,
        policy_mode=payload.policy_mode,
        window_size=payload.window_size,
        model_id=payload.model_id,
    )
    record_audit(
        db,
        actor=actor,
        action="DIAGNOSTIC_RUN",
        entity_type="DiagnosticEvent",
        entity_id=res["diagnostic"].id,
        details={"policy": payload.policy_mode, "outcome": res["diagnostic"].outcome},
    )
    db.commit()
    db.refresh(res["diagnostic"])
    if res["prediction"]:
        db.refresh(res["prediction"])
    return {
        "diagnostic": DiagnosticEventRead.model_validate(res["diagnostic"]),
        "prediction": PredictionRead.model_validate(res["prediction"]) if res["prediction"] else None,
        "trust_assessment": res["trust_assessment"],
        "feature_values": res["feature_values"],
        "explanations": res["explanations"],
    }


@diagnostics_router.get("/events", response_model=list[DiagnosticEventRead])
def list_diagnostic_events(equipment_id: Optional[int] = None, limit: int = 40, db: Session = Depends(get_db)):
    q = db.query(DiagnosticEvent)
    if equipment_id is not None:
        q = q.filter(DiagnosticEvent.equipment_id == equipment_id)
    return q.order_by(DiagnosticEvent.created_at.desc()).limit(limit).all()


@diagnostics_router.get("/predictions", response_model=list[PredictionRead])
def list_predictions(equipment_id: Optional[int] = None, limit: int = 40, db: Session = Depends(get_db)):
    q = db.query(Prediction)
    if equipment_id is not None:
        q = q.filter(Prediction.equipment_id == equipment_id)
    return q.order_by(Prediction.created_at.desc()).limit(limit).all()
