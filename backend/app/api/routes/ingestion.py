"""Manual measurement, CSV dataset upload/mapping, public dataset adapter, and replay endpoints."""

import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_actor_label
from app.core.config import get_settings
from app.database.session import get_db
from app.models.entities import Dataset, Equipment, RawMeasurement
from app.schemas.measurements import (
    CSVImportResult,
    CSVPreviewResponse,
    DatasetRead,
    ManualMeasurementCreate,
    PublicDatasetImportRequest,
    RawMeasurementRead,
    ReplayStartRequest,
)
from app.sensor_trust.engine import assess_equipment_trust
from app.services.audit import record_audit
from app.services.ingestion import (
    REPLAY_SCENARIOS,
    generate_replay_step,
    import_csv_measurements,
    import_public_dataset_sample,
    parse_csv_preview,
    replay_manager,
)

measurements_router = APIRouter(prefix="/api/measurements", tags=["Measurements"])
datasets_router = APIRouter(prefix="/api/datasets", tags=["Datasets"])
replay_router = APIRouter(prefix="/api/replay", tags=["Demo Replay"])


@measurements_router.get("", response_model=list[RawMeasurementRead])
def list_measurements(
    equipment_id: Optional[int] = None,
    data_source: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    q = db.query(RawMeasurement)
    if equipment_id is not None:
        q = q.filter(RawMeasurement.equipment_id == equipment_id)
    if data_source:
        q = q.filter(RawMeasurement.data_source == data_source)
    return q.order_by(RawMeasurement.recorded_at.desc(), RawMeasurement.id.desc()).limit(limit).all()


@measurements_router.post("/manual", status_code=status.HTTP_201_CREATED)
def create_manual_measurement(
    payload: ManualMeasurementCreate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    eq = db.query(Equipment).filter(Equipment.id == payload.equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    if all(v is None for v in (payload.temperature, payload.vibration, payload.rpm, payload.current)):
        raise HTTPException(status_code=400, detail="At least one sensor measurement must be provided.")
    if payload.rpm is not None and payload.rpm < 0:
        raise HTTPException(status_code=422, detail="RPM must be non-negative.")

    ts = payload.recorded_at or datetime.now(timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)

    m = RawMeasurement(
        equipment_id=eq.id,
        data_source=payload.data_source or "MANUAL",
        recorded_at=ts,
        original_timestamp=ts,
        temperature=payload.temperature,
        vibration=payload.vibration,
        rpm=payload.rpm,
        current=payload.current,
        extra_channels=payload.extra_channels,
        is_validated=True,
    )
    db.add(m)
    eq.data_source_mode = m.data_source
    eq.last_updated_at = ts
    db.flush()

    trust_summary = None
    if payload.run_assessment:
        trust_summary = assess_equipment_trust(db, eq, window_size=20, persist_events=True)

    record_audit(db, actor=actor, action="MANUAL_MEASUREMENT", entity_type="RawMeasurement", entity_id=m.id)
    db.commit()
    db.refresh(m)
    return {"measurement": RawMeasurementRead.model_validate(m), "trust_assessment": trust_summary}


@datasets_router.get("", response_model=list[DatasetRead])
def list_datasets(db: Session = Depends(get_db)):
    return db.query(Dataset).order_by(Dataset.created_at.desc()).all()


@datasets_router.post("/preview-csv", response_model=CSVPreviewResponse)
async def preview_csv(file: UploadFile = File(...)):
    settings = get_settings()
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted.")
    raw = await file.read()
    if len(raw) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail=f"CSV exceeds {settings.max_upload_size_mb} MB limit.")
    return parse_csv_preview(raw, file.filename)


@datasets_router.post("/import-csv", response_model=CSVImportResult)
async def import_csv(
    equipment_id: int = Form(...),
    column_mapping_json: str = Form(...),
    dataset_name: Optional[str] = Form(default=None),
    unit_overrides_json: str = Form(default="{}"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    settings = get_settings()
    eq = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted.")
    raw = await file.read()
    if len(raw) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail=f"CSV exceeds {settings.max_upload_size_mb} MB limit.")

    try:
        mapping = json.loads(column_mapping_json)
        units = json.loads(unit_overrides_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON mapping payload: {exc}") from exc

    # Save untouched original upload for provenance
    safe_name = f"{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{file.filename.replace(' ', '_')}"
    (settings.upload_dir / safe_name).write_bytes(raw)

    result = import_csv_measurements(
        db=db,
        equipment=eq,
        content_bytes=raw,
        filename=file.filename,
        column_mapping=mapping,
        dataset_name=dataset_name,
        unit_overrides=units,
    )
    record_audit(
        db,
        actor=actor,
        action="CSV_IMPORT",
        entity_type="Dataset",
        entity_id=result["dataset"].id,
        details={"accepted": result["accepted_count"], "rejected": result["rejected_count"]},
    )
    db.commit()
    db.refresh(result["dataset"])
    return result


@datasets_router.post("/import-public", response_model=DatasetRead, status_code=status.HTTP_201_CREATED)
def import_public_dataset(
    payload: PublicDatasetImportRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_label),
):
    eq = db.query(Equipment).filter(Equipment.id == payload.equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    ds = import_public_dataset_sample(
        db=db,
        equipment=eq,
        dataset_kind=payload.dataset_kind,
        row_limit=payload.row_limit,
    )
    record_audit(
        db,
        actor=actor,
        action="PUBLIC_DATASET_IMPORT",
        entity_type="Dataset",
        entity_id=ds.id,
        details={"kind": payload.dataset_kind, "rows": ds.accepted_rows},
    )
    db.commit()
    db.refresh(ds)
    return ds


@replay_router.get("/scenarios")
def list_replay_scenarios():
    return {
        "scenarios": [{"id": k, "label": v} for k, v in REPLAY_SCENARIOS.items()],
        "provenance_note": "All replay telemetry is explicitly labelled REPLAY / SYNTHETIC with preserved original_timestamp.",
    }


@replay_router.get("/status/{equipment_id}")
def get_replay_status(equipment_id: int):
    return replay_manager.get_status(equipment_id)


@replay_router.post("/start")
def start_replay(payload: ReplayStartRequest, db: Session = Depends(get_db)):
    eq = db.query(Equipment).filter(Equipment.id == payload.equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    state = replay_manager.start(eq.id, payload.scenario, payload.speed_multiplier)
    generated = []
    for _ in range(payload.batch_size):
        state["step"] += 1
        m = generate_replay_step(db, eq, state["scenario"], state["step"], data_source="REPLAY")
        generated.append(RawMeasurementRead.model_validate(m))
    trust = assess_equipment_trust(db, eq, window_size=20, persist_events=True)
    db.commit()
    return {"state": state, "generated": generated, "trust_assessment": trust}


@replay_router.post("/step/{equipment_id}")
def step_replay(equipment_id: int, batch_size: int = 1, db: Session = Depends(get_db)):
    eq = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="Equipment not found")
    state = replay_manager.get_status(equipment_id)
    if state.get("status") != "RUNNING":
        return {"state": state, "generated": [], "message": "Replay is not currently RUNNING."}
    generated = []
    for _ in range(max(1, min(batch_size, 20))):
        state["step"] = state.get("step", 0) + 1
        m = generate_replay_step(db, eq, state.get("scenario", "normal"), state["step"], data_source="REPLAY")
        generated.append(RawMeasurementRead.model_validate(m))
    trust = assess_equipment_trust(db, eq, window_size=20, persist_events=True)
    db.commit()
    return {"state": state, "generated": generated, "trust_assessment": trust}


@replay_router.post("/pause/{equipment_id}")
def pause_replay(equipment_id: int):
    return replay_manager.pause(equipment_id)


@replay_router.post("/resume/{equipment_id}")
def resume_replay(equipment_id: int):
    return replay_manager.resume(equipment_id)


@replay_router.post("/stop/{equipment_id}")
def stop_replay(equipment_id: int):
    return replay_manager.stop(equipment_id)


@replay_router.post("/speed/{equipment_id}")
def set_replay_speed(equipment_id: int, speed_multiplier: float = 1.0):
    return replay_manager.set_speed(equipment_id, max(0.25, min(speed_multiplier, 20.0)))
