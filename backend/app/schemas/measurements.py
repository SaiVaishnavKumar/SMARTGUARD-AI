"""Measurement, dataset, and replay schemas."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ManualMeasurementCreate(BaseModel):
    equipment_id: int
    temperature: Optional[float] = None
    vibration: Optional[float] = None
    rpm: Optional[float] = None
    current: Optional[float] = None
    recorded_at: Optional[datetime] = None
    data_source: str = Field(default="MANUAL")
    extra_channels: dict[str, Any] = Field(default_factory=dict)
    run_assessment: bool = True


class RawMeasurementRead(ORMModel):
    id: int
    equipment_id: int
    dataset_id: Optional[int]
    device_id: Optional[int]
    data_source: str
    scenario_name: Optional[str]
    recorded_at: datetime
    original_timestamp: Optional[datetime]
    replay_timestamp: Optional[datetime]
    sequence_number: Optional[int]
    temperature: Optional[float]
    vibration: Optional[float]
    rpm: Optional[float]
    current: Optional[float]
    extra_channels: dict[str, Any]
    label: Optional[str]
    is_fault_injected: bool
    is_validated: bool
    created_at: datetime


class DatasetRead(ORMModel):
    id: int
    name: str
    dataset_type: str
    source_provenance: str
    filename: Optional[str]
    equipment_id: Optional[int]
    total_rows: int
    accepted_rows: int
    rejected_rows: int
    available_channels: list[str]
    column_mapping: dict[str, Any]
    validation_summary: dict[str, Any]
    has_labels: bool
    created_at: datetime


class CSVPreviewResponse(BaseModel):
    filename: str
    detected_columns: list[str]
    suggested_mapping: dict[str, Optional[str]]
    preview_rows: list[dict[str, Any]]
    total_rows: int


class CSVRejectedRow(BaseModel):
    row_number: int
    raw_row: dict[str, Any]
    reasons: list[str]


class CSVImportResult(BaseModel):
    dataset: DatasetRead
    accepted_count: int
    rejected_count: int
    accepted_preview: list[dict[str, Any]]
    rejected_rows: list[CSVRejectedRow]


class PublicDatasetImportRequest(BaseModel):
    dataset_kind: str = Field(..., pattern="^(AI4I_2020|CWRU_BEARING|PADERBORN_BEARING)$")
    equipment_id: int
    row_limit: int = Field(default=120, ge=10, le=2000)


class ReplayStartRequest(BaseModel):
    equipment_id: int
    scenario: str = Field(default="normal")
    speed_multiplier: float = Field(default=1.0, ge=0.25, le=20.0)
    batch_size: int = Field(default=1, ge=1, le=20)
